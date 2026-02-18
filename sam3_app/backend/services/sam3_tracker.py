"""
SAM3 model wrapper for video tracking.
"""

import gc
import logging
import os
import shutil
import traceback
import torch
import numpy as np
from typing import List, Dict, Optional, Any, Callable
from pathlib import Path

from config import SAM3_CHUNK_SIZE, SAM3_IOU_THRESHOLD
from models.detection import Detection, TrackingData
from utils.video_utils import VideoFrameReader, extract_chunk_frames
from .id_resolver import match_detections_across_chunks

logger = logging.getLogger(__name__)


class SAM3Tracker:
    """
    SAM3-based video object tracker with chunked processing.
    """

    def __init__(self):
        self.predictor = None
        self._model_loaded = False
        self._segment_sessions = {}  # video_id -> {session_id, frame_dir, frame_index}

    def load_model(self):
        """Load the SAM3 model."""
        if self._model_loaded:
            return

        try:
            from sam3.model_builder import build_sam3_video_predictor

            # Use GPU 0
            gpus_to_use = [0] if torch.cuda.is_available() else []
            self.predictor = build_sam3_video_predictor(gpus_to_use=gpus_to_use)
            self._model_loaded = True
            print("SAM3 model loaded successfully")
        except ImportError as e:
            print(f"Warning: SAM3 not available: {e}")
            raise RuntimeError("SAM3 model package not installed")

    def unload_model(self):
        """Unload the model and free GPU memory."""
        if self.predictor is not None:
            del self.predictor
            self.predictor = None
            self._model_loaded = False
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    def detect_objects(
        self,
        temp_frame_dir: str,
        text_prompt: str,
        frame_index: int = 0,
    ) -> List[dict]:
        """
        Detect objects on a single frame using text prompt.

        Args:
            temp_frame_dir: Directory containing extracted frames
            text_prompt: Text description of objects to detect
            frame_index: Which frame to detect on (default 0)

        Returns:
            List of detection dicts with box_xywh, prob, obj_id
        """
        if not self._model_loaded:
            self.load_model()

        # Start session
        response = self.predictor.handle_request({
            "type": "start_session",
            "resource_path": temp_frame_dir,
        })
        session_id = response["session_id"]

        # Reset session
        self.predictor.handle_request({
            "type": "reset_session",
            "session_id": session_id,
        })

        # Add text prompt
        response = self.predictor.handle_request({
            "type": "add_prompt",
            "session_id": session_id,
            "frame_index": frame_index,
            "text": text_prompt,
        })

        outputs = response.get("outputs", {})
        detections = []

        obj_ids = outputs.get("out_obj_ids", [])
        boxes = outputs.get("out_boxes_xywh", [])
        probs = outputs.get("out_probs", [])

        for i, obj_id in enumerate(obj_ids):
            detections.append({
                "obj_id": int(obj_id),
                "box_xywh": boxes[i] if i < len(boxes) else [0, 0, 0, 0],
                "prob": float(probs[i]) if i < len(probs) else 0.0,
            })

        # Close session
        self.predictor.handle_request({
            "type": "close_session",
            "session_id": session_id,
        })

        return detections

    # --- Segment session methods (for click-to-segment) ---

    def init_segment_session(self, video_id: str, frame_dir: str, frame_index: int = 0):
        """Start a persistent SAM3 session for interactive segmentation."""
        logger.info("[init_segment_session] video_id=%s, frame_dir=%s, frame_index=%d", video_id, frame_dir, frame_index)

        if not self._model_loaded:
            logger.info("[init_segment_session] Loading model...")
            self.load_model()
            logger.info("[init_segment_session] Model loaded")

        # Close existing session for this video if any
        if video_id in self._segment_sessions:
            logger.info("[init_segment_session] Closing existing session for video %s", video_id)
            self.close_segment_session(video_id)

        logger.info("[init_segment_session] Starting SAM3 session with resource_path=%s", frame_dir)
        response = self.predictor.handle_request({
            "type": "start_session",
            "resource_path": frame_dir,
        })
        session_id = response["session_id"]
        logger.info("[init_segment_session] Got session_id=%s", session_id)

        logger.info("[init_segment_session] Resetting session...")
        self.predictor.handle_request({
            "type": "reset_session",
            "session_id": session_id,
        })

        # Seed the cached_frame_outputs so point prompts work without
        # a prior text-prompt detection pass.  SAM3's add_tracker_new_points
        # asserts that cached_frame_outputs[frame_idx] exists; text prompts
        # normally populate this, but for click-only we seed empty dicts.
        session_state = self.predictor._get_session(session_id)["state"]
        num_frames = session_state["num_frames"]
        for fidx in range(num_frames):
            session_state["cached_frame_outputs"][fidx] = {}
        logger.info("[init_segment_session] Seeded cached_frame_outputs for %d frames", num_frames)

        self._segment_sessions[video_id] = {
            "session_id": session_id,
            "frame_dir": frame_dir,
            "frame_index": frame_index,
        }
        logger.info("[init_segment_session] Session ready for video %s, frame %d", video_id, frame_index)

    def segment_click(
        self,
        video_id: str,
        x_rel: float,
        y_rel: float,
        obj_id: int,
        label: int = 1,
    ) -> dict:
        """
        Add a point click to the segment session.

        Args:
            video_id: Video session ID
            x_rel: X coordinate in 0-1 relative range
            y_rel: Y coordinate in 0-1 relative range
            obj_id: Track/object ID to assign
            label: 1 for positive click, 0 for negative

        Returns:
            Dict with obj_id, box_xywh (relative), prob
        """
        logger.info("[segment_click] video_id=%s, x_rel=%.4f, y_rel=%.4f, obj_id=%d, label=%d",
                     video_id, x_rel, y_rel, obj_id, label)

        seg = self._segment_sessions.get(video_id)
        if not seg:
            logger.error("[segment_click] No segment session found for video %s. Active sessions: %s",
                         video_id, list(self._segment_sessions.keys()))
            raise RuntimeError(f"No segment session for video {video_id}")

        logger.info("[segment_click] Using session_id=%s, frame_index=%d",
                     seg["session_id"], seg["frame_index"])

        points = torch.tensor([[x_rel, y_rel]], dtype=torch.float32)
        point_labels = torch.tensor([label], dtype=torch.int32)

        logger.info("[segment_click] Sending add_prompt request...")
        response = self.predictor.handle_request({
            "type": "add_prompt",
            "session_id": seg["session_id"],
            "frame_index": 0,
            "points": points,
            "point_labels": point_labels,
            "obj_id": obj_id,
        })
        logger.info("[segment_click] add_prompt response keys: %s", list(response.keys()))

        outputs = response.get("outputs", {})
        obj_ids = outputs.get("out_obj_ids", [])
        boxes = outputs.get("out_boxes_xywh", [])
        probs = outputs.get("out_probs", [])

        logger.info("[segment_click] outputs: obj_ids=%s, num_boxes=%d, num_probs=%d",
                     list(obj_ids), len(boxes), len(probs))
        if len(boxes) > 0:
            logger.info("[segment_click] First box: %s", boxes[0])

        # Find the result for our obj_id
        for i, oid in enumerate(obj_ids):
            if int(oid) == obj_id:
                result = {
                    "obj_id": obj_id,
                    "box_xywh": boxes[i] if i < len(boxes) else [0, 0, 0, 0],
                    "prob": float(probs[i]) if i < len(probs) else 0.0,
                }
                logger.info("[segment_click] Matched obj_id=%d, result=%s", obj_id, result)
                return result

        # Fallback: return last result
        if obj_ids:
            idx = len(obj_ids) - 1
            result = {
                "obj_id": int(obj_ids[idx]),
                "box_xywh": boxes[idx] if idx < len(boxes) else [0, 0, 0, 0],
                "prob": float(probs[idx]) if idx < len(probs) else 0.0,
            }
            logger.warning("[segment_click] obj_id=%d not found in results, using fallback idx=%d, result=%s",
                           obj_id, idx, result)
            return result

        logger.warning("[segment_click] No results at all, returning zero box")
        return {"obj_id": obj_id, "box_xywh": [0, 0, 0, 0], "prob": 0.0}

    def segment_remove_object(self, video_id: str, obj_id: int):
        """Remove an object from the segment session."""
        seg = self._segment_sessions.get(video_id)
        if not seg:
            raise RuntimeError(f"No segment session for video {video_id}")

        self.predictor.handle_request({
            "type": "remove_object",
            "session_id": seg["session_id"],
            "obj_id": obj_id,
        })

    def close_segment_session(self, video_id: str):
        """Close the segment session and clean up."""
        seg = self._segment_sessions.pop(video_id, None)
        if not seg:
            return

        try:
            self.predictor.handle_request({
                "type": "close_session",
                "session_id": seg["session_id"],
            })
        except Exception as e:
            print(f"[Segment] Error closing session: {e}")

        # Clean up temp frame dir
        frame_dir = seg.get("frame_dir", "")
        if frame_dir and os.path.exists(frame_dir):
            shutil.rmtree(frame_dir)

        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

        print(f"[Segment] Closed session for video {video_id}")

    def has_segment_session(self, video_id: str) -> bool:
        """Check if a segment session exists for this video."""
        return video_id in self._segment_sessions

    def get_segment_frame_index(self, video_id: str) -> Optional[int]:
        """Get the frame index of the current segment session."""
        seg = self._segment_sessions.get(video_id)
        return seg["frame_index"] if seg else None

    # --- Tracking methods ---

    def track_video_chunked(
        self,
        video_path: str,
        frame_reader: VideoFrameReader,
        start_frame: int,
        end_frame: Optional[int] = None,
        boxes: List[dict] = None,
        text_prompt: Optional[str] = None,
        chunk_size: int = SAM3_CHUNK_SIZE,
        iou_threshold: float = SAM3_IOU_THRESHOLD,
        session_dir: Path = None,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> "TrackingData":
        """
        Track objects through video using chunked processing.

        Args:
            video_path: Path to video file
            frame_reader: VideoFrameReader instance
            start_frame: Frame to start tracking from
            end_frame: Frame to stop tracking at (inclusive). None = last frame.
            boxes: Initial bounding boxes (user-drawn)
            text_prompt: Optional text prompt
            chunk_size: Frames per chunk
            iou_threshold: IoU threshold for cross-chunk matching
            session_dir: Directory for temp files
            progress_callback: Optional callback(current_frame, total_frames)

        Returns:
            TrackingData with all detections
        """
        if boxes is None:
            boxes = []

        if not self._model_loaded:
            self.load_model()

        total_frames = len(frame_reader)
        effective_end = min(end_frame, total_frames - 1) if end_frame is not None else total_frames - 1
        remaining_frames = effective_end - start_frame + 1
        num_chunks = (remaining_frames + chunk_size - 1) // chunk_size

        # Avoid tiny last chunks (can cause SAM3 session issues)
        # If the last chunk would have fewer than 10% of chunk_size frames,
        # merge it into the previous chunk
        if num_chunks > 1:
            last_chunk_frames = remaining_frames - (num_chunks - 1) * chunk_size
            if last_chunk_frames < max(chunk_size // 10, 10):
                num_chunks -= 1

        width, height = frame_reader.frame_size

        # Temp directory for chunk frames
        temp_chunk_dir = str(session_dir / "_temp_chunk_frames") if session_dir else "/tmp/_temp_chunk_frames"

        # Track state across chunks
        prev_chunk_last_detections = []
        next_global_id = 0
        tracking_data = TrackingData()

        # Initial ID mapping from user boxes
        initial_id_mapping = {}
        for box in boxes:
            initial_id_mapping[box["track_id"]] = box["track_id"]
            if box["track_id"] >= next_global_id:
                next_global_id = box["track_id"] + 1

        for chunk_idx in range(num_chunks):
            chunk_start = start_frame + (chunk_idx * chunk_size)
            chunk_end = min(chunk_start + chunk_size, effective_end + 1)
            chunk_frame_count = chunk_end - chunk_start

            # Extract chunk frames
            extract_chunk_frames(video_path, chunk_start, chunk_end, temp_chunk_dir, show_progress=False)

            # Start SAM3 session
            response = self.predictor.handle_request({
                "type": "start_session",
                "resource_path": temp_chunk_dir,
            })
            session_id = response["session_id"]

            # Reset session
            self.predictor.handle_request({
                "type": "reset_session",
                "session_id": session_id,
            })

            # Seed cached_frame_outputs so point prompts work without
            # a prior text-prompt detection pass.  SAM3's add_tracker_new_points
            # asserts that cached_frame_outputs[frame_idx] exists.
            session_state = self.predictor._get_session(session_id)["state"]
            num_chunk_frames = session_state["num_frames"]
            for fidx in range(num_chunk_frames):
                session_state["cached_frame_outputs"][fidx] = {}

            # Build ID mapping for this chunk
            chunk_id_mapping = {}

            if chunk_idx == 0:
                # First chunk: use user-provided boxes and/or text prompt
                if text_prompt:
                    response = self.predictor.handle_request({
                        "type": "add_prompt",
                        "session_id": session_id,
                        "frame_index": 0,
                        "text": text_prompt,
                    })
                    outputs = response.get("outputs", {})
                    for i, obj_id in enumerate(outputs.get("out_obj_ids", [])):
                        chunk_id_mapping[int(obj_id)] = next_global_id
                        next_global_id += 1

                # Add user-drawn boxes as point prompts (center of each box)
                # SAM3's bounding_boxes prompt doesn't properly initialize tracking,
                # but point prompts work reliably (proven in notebook examples)
                for box in boxes:
                    # Compute center point in relative coords
                    cx_rel = (box["x"] + box["width"] / 2) / width
                    cy_rel = (box["y"] + box["height"] / 2) / height

                    print(f"[DEBUG] Adding point prompt: track_id={box['track_id']}, "
                          f"center_abs=({box['x'] + box['width']/2:.1f}, {box['y'] + box['height']/2:.1f}), "
                          f"center_rel=({cx_rel:.4f}, {cy_rel:.4f}), "
                          f"video_size=({width}x{height})")

                    points = torch.tensor(
                        [[cx_rel, cy_rel]],
                        dtype=torch.float32,
                    )
                    point_labels = torch.tensor([1], dtype=torch.int32)

                    response = self.predictor.handle_request({
                        "type": "add_prompt",
                        "session_id": session_id,
                        "frame_index": 0,
                        "points": points,
                        "point_labels": point_labels,
                        "obj_id": box["track_id"],
                    })

                    # Log the response to debug
                    outputs = response.get("outputs", {})
                    out_ids = outputs.get("out_obj_ids", [])
                    out_boxes = outputs.get("out_boxes_xywh", [])
                    print(f"[DEBUG] add_prompt response: obj_ids={list(out_ids)}, "
                          f"num_boxes={len(out_boxes)}")

                    chunk_id_mapping[box["track_id"]] = box["track_id"]
            else:
                # Subsequent chunks: use center points from previous chunk's last detections
                if prev_chunk_last_detections:
                    for det in prev_chunk_last_detections:
                        global_id = det['global_id']
                        box_xywh = det['box_xywh']

                        # Convert box center to point prompt
                        cx = float(box_xywh[0]) + float(box_xywh[2]) / 2
                        cy = float(box_xywh[1]) + float(box_xywh[3]) / 2

                        points = torch.tensor(
                            [[cx, cy]],
                            dtype=torch.float32,
                        )
                        point_labels = torch.tensor([1], dtype=torch.int32)

                        self.predictor.handle_request({
                            "type": "add_prompt",
                            "session_id": session_id,
                            "frame_index": 0,
                            "points": points,
                            "point_labels": point_labels,
                            "obj_id": int(global_id),
                        })
                        chunk_id_mapping[int(global_id)] = int(global_id)
                elif text_prompt:
                    # Fallback: re-detect with text prompt and match IDs
                    response = self.predictor.handle_request({
                        "type": "add_prompt",
                        "session_id": session_id,
                        "frame_index": 0,
                        "text": text_prompt,
                    })

            # Propagate through chunk
            chunk_last_frame_outputs = None
            _debug_logged = 0

            for response in self.predictor.handle_stream_request({
                "type": "propagate_in_video",
                "session_id": session_id,
                "start_frame_index": 0,
            }):
                relative_frame_idx = response["frame_index"]
                absolute_frame_idx = chunk_start + relative_frame_idx
                outputs = response["outputs"]

                # Log first few frames for debugging
                if _debug_logged < 3:
                    out_ids = outputs.get("out_obj_ids", [])
                    out_boxes = outputs.get("out_boxes_xywh", [])
                    print(f"[DEBUG] Propagation frame {absolute_frame_idx}: "
                          f"obj_ids={list(out_ids)}, num_boxes={len(out_boxes)}")
                    _debug_logged += 1

                # Check for new objects
                for obj_id in outputs.get("out_obj_ids", []):
                    obj_id = int(obj_id)
                    if obj_id not in chunk_id_mapping:
                        chunk_id_mapping[obj_id] = next_global_id
                        next_global_id += 1

                # Build detections for this frame
                frame_detections = []
                obj_ids = outputs.get("out_obj_ids", [])
                boxes_xywh = outputs.get("out_boxes_xywh", [])
                probs = outputs.get("out_probs", [])
                masks = outputs.get("out_binary_masks", [])

                for i, obj_id in enumerate(obj_ids):
                    local_id = int(obj_id)
                    global_id = chunk_id_mapping.get(local_id, local_id)

                    box = boxes_xywh[i] if i < len(boxes_xywh) else [0, 0, 0, 0]
                    prob = float(probs[i]) if i < len(probs) else 0.0

                    # Convert relative to absolute
                    detection = Detection.from_relative(
                        track_id=global_id,
                        x_rel=box[0],
                        y_rel=box[1],
                        w_rel=box[2],
                        h_rel=box[3],
                        confidence=prob,
                        frame_index=absolute_frame_idx,
                        video_width=width,
                        video_height=height,
                        mask=masks[i] if i < len(masks) else None,
                    )
                    frame_detections.append(detection)

                # Store in tracking data
                tracking_data.add_frame(absolute_frame_idx, frame_detections)

                # Report progress
                if progress_callback:
                    progress_callback(absolute_frame_idx, total_frames)

                chunk_last_frame_outputs = outputs

            # Store last frame detections for next chunk
            prev_chunk_last_detections = []
            if chunk_last_frame_outputs is not None:
                obj_ids = chunk_last_frame_outputs.get("out_obj_ids", [])
                boxes_xywh = chunk_last_frame_outputs.get("out_boxes_xywh", [])

                for i, obj_id in enumerate(obj_ids):
                    local_id = int(obj_id)
                    global_id = chunk_id_mapping.get(local_id, local_id)
                    box = boxes_xywh[i] if i < len(boxes_xywh) else [0, 0, 0, 0]

                    prev_chunk_last_detections.append({
                        'global_id': global_id,
                        'box_xywh': box,
                    })

            # Close session and clear memory
            self.predictor.handle_request({
                "type": "close_session",
                "session_id": session_id,
            })
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

            # Clean up temp frames
            if os.path.exists(temp_chunk_dir):
                shutil.rmtree(temp_chunk_dir)

            # Report chunk boundary progress
            if progress_callback:
                progress_callback(chunk_end - 1, total_frames)

        return tracking_data


# Global tracker instance
sam3_tracker = SAM3Tracker()
