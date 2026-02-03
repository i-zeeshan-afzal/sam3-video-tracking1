"""
SAM3 model wrapper for video tracking.
"""

import gc
import os
import torch
import numpy as np
from typing import List, Dict, Optional, Any, AsyncGenerator
from pathlib import Path

from config import SAM3_CHUNK_SIZE, SAM3_IOU_THRESHOLD
from models.detection import Detection, TrackingData
from utils.video_utils import VideoFrameReader, extract_chunk_frames
from .id_resolver import match_detections_across_chunks


class SAM3Tracker:
    """
    SAM3-based video object tracker with chunked processing.
    """

    def __init__(self):
        self.predictor = None
        self._model_loaded = False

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

    async def track_video_chunked(
        self,
        video_path: str,
        frame_reader: VideoFrameReader,
        start_frame: int,
        boxes: List[dict],
        text_prompt: Optional[str],
        chunk_size: int = SAM3_CHUNK_SIZE,
        iou_threshold: float = SAM3_IOU_THRESHOLD,
        session_dir: Path = None,
    ) -> AsyncGenerator[dict, None]:
        """
        Track objects through video using chunked processing.
        Yields progress messages for WebSocket streaming.

        Args:
            video_path: Path to video file
            frame_reader: VideoFrameReader instance
            start_frame: Frame to start tracking from
            boxes: Initial bounding boxes (user-drawn)
            text_prompt: Optional text prompt
            chunk_size: Frames per chunk
            iou_threshold: IoU threshold for cross-chunk matching
            session_dir: Directory for temp files

        Yields:
            Dict messages for WebSocket streaming
        """
        if not self._model_loaded:
            self.load_model()

        total_frames = len(frame_reader)
        remaining_frames = total_frames - start_frame
        num_chunks = (remaining_frames + chunk_size - 1) // chunk_size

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
            chunk_end = min(chunk_start + chunk_size, total_frames)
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

                # Add user-drawn boxes
                for box in boxes:
                    # Convert absolute pixels to relative coords
                    x_rel = box["x"] / width
                    y_rel = box["y"] / height
                    w_rel = box["width"] / width
                    h_rel = box["height"] / height

                    self.predictor.handle_request({
                        "type": "add_prompt",
                        "session_id": session_id,
                        "frame_index": 0,
                        "bounding_boxes": [[x_rel, y_rel, w_rel, h_rel]],
                        "bounding_box_labels": [1],
                        "obj_id": box["track_id"],
                    })
                    chunk_id_mapping[box["track_id"]] = box["track_id"]
            else:
                # Subsequent chunks: use bounding boxes from previous chunk
                if prev_chunk_last_detections:
                    for det in prev_chunk_last_detections:
                        global_id = det['global_id']
                        box_xywh = det['box_xywh']

                        self.predictor.handle_request({
                            "type": "add_prompt",
                            "session_id": session_id,
                            "frame_index": 0,
                            "bounding_boxes": [[float(x) for x in box_xywh]],
                            "bounding_box_labels": [1],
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

            for response in self.predictor.handle_stream_request({
                "type": "propagate_in_video",
                "session_id": session_id,
            }):
                relative_frame_idx = response["frame_index"]
                absolute_frame_idx = chunk_start + relative_frame_idx
                outputs = response["outputs"]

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

                # Yield progress message
                yield {
                    "type": "tracking_frame",
                    "frame_index": absolute_frame_idx,
                    "total_frames": total_frames,
                    "chunk_index": chunk_idx,
                    "total_chunks": num_chunks,
                    "detections": [d.to_dict() for d in frame_detections],
                }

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
            import shutil
            if os.path.exists(temp_chunk_dir):
                shutil.rmtree(temp_chunk_dir)

            # Yield chunk complete message
            yield {
                "type": "chunk_complete",
                "chunk_index": chunk_idx,
                "total_chunks": num_chunks,
                "objects_carried": len(prev_chunk_last_detections),
            }

        # Yield tracking complete message
        yield {
            "type": "tracking_complete",
            "total_frames": tracking_data.total_frames,
            "total_detections": tracking_data.total_detections,
            "unique_tracks": tracking_data.unique_tracks,
            "tracking_data": tracking_data,
        }


# Global tracker instance
sam3_tracker = SAM3Tracker()
