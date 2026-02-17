"""
Video Tracking with Bounding Box Continuity

This script tracks objects across long videos using chunked processing:
- First chunk: Uses TEXT PROMPT to detect objects
- Subsequent chunks: Uses BOUNDING BOXES from previous chunk to continue tracking

This approach provides better tracking continuity than re-detecting with text
prompts for each chunk.

Memory-efficient: Extracts frames to temporary folders to avoid OOM errors.
"""

# =============================================================================
# 1. Setup and Imports
# =============================================================================

import os
import gc
import csv
import glob
import cv2
import torch
import shutil
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image
from tqdm import tqdm
from torchvision.ops import masks_to_boxes

import sam3
from sam3.model_builder import build_sam3_video_predictor
from sam3.visualization_utils import (
    load_frame,
    prepare_masks_for_visualization,
    visualize_formatted_frame_output,
    COLORS,
)

# Check GPU availability
print(f"PyTorch version: {torch.__version__}")
print(f"CUDA available: {torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"GPU: {torch.cuda.get_device_name(0)}")
    print(f"GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB")

# =============================================================================
# 2. Configuration
# =============================================================================

# ============== USER CONFIGURATION ==============

# Input video path (can be MP4 file or folder of JPEG frames)
VIDEO_PATH = "B6_C1_D2_4567_4630_corrected.mp4"  # Change this to your video path

# Text prompt describing the object(s) to track (ONLY used for first chunk)
PROMPT_TEXT = "animal"  # Change this to your desired prompt

# Output paths
OUTPUT_VIDEO_PATH = "output_bbox_tracking.mp4"
OUTPUT_CSV_PATH = "bbox_tracking_detections.csv"

# Visualization settings
OUTPUT_FPS = 24  # Output video FPS
MASK_ALPHA = 0.5  # Transparency of mask overlay (0-1)

# Chunked processing settings
CHUNK_SIZE = 500  # Number of frames per chunk (adjust based on GPU memory)

ALWAYS_TEXT_PROMPT = True

# Detection retry settings (if first frame detection fails, try subsequent frames)
MAX_DETECTION_ATTEMPTS = 150  # Max frames to try for text detection

# =============================================================================
# 3. Build SAM3 Video Predictor
# =============================================================================

# Use all available GPUs
gpus_to_use = range(torch.cuda.device_count())
print(f"Using GPUs: {list(gpus_to_use)}")

# Build the video predictor
predictor = build_sam3_video_predictor(gpus_to_use=gpus_to_use)
predictor.model.score_threshold_detection=0.3

print("Model loaded successfully!")

# =============================================================================
# 4. Helper Classes and Functions
# =============================================================================

class VideoFrameReader:
    """Memory-efficient video frame reader that loads frames on-demand."""

    def __init__(self, video_path):
        self.video_path = video_path
        self.is_mp4 = isinstance(video_path, str) and video_path.endswith(".mp4")
        self._frame_count = None
        self._frame_size = None
        self._fps = None

        if self.is_mp4:
            cap = cv2.VideoCapture(video_path)
            self._frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            self._fps = cap.get(cv2.CAP_PROP_FPS)
            self._frame_size = (
                int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            )
            cap.release()
            print(f"Video: {self._frame_count} frames, {self._frame_size[0]}x{self._frame_size[1]}, {self._fps:.1f} fps")
        else:
            self.frame_files = glob.glob(os.path.join(video_path, "*.jpg"))
            try:
                self.frame_files.sort(key=lambda p: int(os.path.splitext(os.path.basename(p))[0]))
            except ValueError:
                self.frame_files.sort()
            self._frame_count = len(self.frame_files)
            if self._frame_count > 0:
                sample = cv2.imread(self.frame_files[0])
                self._frame_size = (sample.shape[1], sample.shape[0])
            print(f"Found {self._frame_count} JPEG frames")

    def __len__(self):
        return self._frame_count

    def __getitem__(self, idx):
        if self.is_mp4:
            cap = cv2.VideoCapture(self.video_path)
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = cap.read()
            cap.release()
            if ret:
                return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            return None
        else:
            if 0 <= idx < len(self.frame_files):
                return load_frame(self.frame_files[idx])
            return None

    @property
    def frame_count(self):
        return self._frame_count

    @property
    def frame_size(self):
        return self._frame_size

    @property
    def fps(self):
        return self._fps if self._fps else 24.0


def extract_chunk_frames(video_path, chunk_start, chunk_end, temp_dir):
    """Extract a chunk of frames from video to a temporary JPEG folder."""
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    os.makedirs(temp_dir, exist_ok=True)

    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, chunk_start)

    print(f"Extracting frames {chunk_start}-{chunk_end - 1} to {temp_dir}...")
    for i in tqdm(range(chunk_end - chunk_start), desc="Extracting frames"):
        ret, frame = cap.read()
        if not ret:
            break
        frame_path = os.path.join(temp_dir, f"{i:06d}.jpg")
        cv2.imwrite(frame_path, frame)

    cap.release()
    return temp_dir


def render_frame_with_bbox(img, outputs, frame_idx=None, prompt_text="", alpha=0.5, id_mapping=None):
    """Render a frame with masks and bounding boxes."""
    if id_mapping is None:
        id_mapping = {}

    if img.dtype == np.float32 or img.max() <= 1.0:
        img = (img * 255).astype(np.uint8)
    img = img[..., :3]
    height, width = img.shape[:2]
    overlay = img.copy()

    # Draw masks
    for i in range(len(outputs["out_probs"])):
        local_id = outputs["out_obj_ids"][i]
        display_id = id_mapping.get(int(local_id), int(local_id))
        color = COLORS[display_id % len(COLORS)]
        color255 = (color * 255).astype(np.uint8)
        mask = outputs["out_binary_masks"][i]

        if mask.shape != img.shape[:2]:
            mask = cv2.resize(mask.astype(np.float32), (width, height), interpolation=cv2.INTER_NEAREST)
        mask_bool = mask > 0.5

        for c in range(3):
            overlay[..., c][mask_bool] = (
                alpha * color255[c] + (1 - alpha) * overlay[..., c][mask_bool]
            ).astype(np.uint8)

    # Draw bounding boxes and labels
    for i in range(len(outputs["out_probs"])):
        box_xywh = outputs["out_boxes_xywh"][i]
        local_id = outputs["out_obj_ids"][i]
        display_id = id_mapping.get(int(local_id), int(local_id))
        prob = outputs["out_probs"][i]
        color = COLORS[display_id % len(COLORS)]
        color255 = tuple(int(x * 255) for x in color)

        x, y, w, h = box_xywh
        x1, y1 = int(x * width), int(y * height)
        x2, y2 = int((x + w) * width), int((y + h) * height)

        cv2.rectangle(overlay, (x1, y1), (x2, y2), color255, 2)

        label = f"ID:{display_id} ({prob:.2f})" if prob is not None else f"ID:{display_id}"
        (text_w, text_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        cv2.rectangle(overlay, (x1, max(0, y1 - text_h - 10)), (x1 + text_w, y1), color255, -1)
        cv2.putText(overlay, label, (x1, max(text_h + 5, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)

    # Frame info overlay
    if frame_idx is not None:
        info_text = f"Frame {frame_idx} | Tracking: '{prompt_text}'"
        cv2.putText(overlay, info_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)

    return overlay




# =============================================================================
# 5. Main Tracking Function with Bounding Box Continuity
# =============================================================================

def track_video_with_bbox_continuity(
    predictor,
    video_path,
    frame_reader,
    output_path,
    csv_path,
    prompt_text,
    chunk_size=500,
    alpha=0.5,
    fps=24
):
    """
    Process video in chunks with bounding box continuity:
    - First chunk: Use text prompt to detect objects
    - Subsequent chunks: Use bounding boxes from previous chunk to initialize tracking

    Args:
        predictor: SAM3 video predictor
        video_path: Path to the video file
        frame_reader: VideoFrameReader instance
        output_path: Path to save output video
        csv_path: Path to save CSV with detection data
        prompt_text: Text prompt (only used for first chunk)
        chunk_size: Number of frames per chunk
        alpha: Mask overlay transparency
        fps: Output video FPS

    Returns:
        tuple: (output_video_path, csv_path, stats_dict)
    """
    width, height = frame_reader.frame_size
    total_frames = len(frame_reader)
    num_chunks = (total_frames + chunk_size - 1) // chunk_size

    # Temporary directory for chunk frames
    temp_chunk_dir = os.path.join(os.path.dirname(video_path) or ".", "_temp_chunk_frames")

    print(f"\n{'='*60}")
    print("TRACKING WITH BOUNDING BOX CONTINUITY")
    print(f"{'='*60}")
    print(f"Video: {width}x{height} @ {fps}fps")
    print(f"Total frames: {total_frames}")
    print(f"Chunk size: {chunk_size} frames")
    print(f"Number of chunks: {num_chunks}")
    print(f"First chunk: Text prompt detection")
    print(f"Subsequent chunks: Bounding box tracking")
    print(f"{'='*60}\n")

    # Check ffmpeg availability
    ffmpeg_available = shutil.which("ffmpeg") is not None

    if ffmpeg_available:
        temp_video_path = "temp_output.mp4"
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(temp_video_path, fourcc, fps, (width, height))
    else:
        fourcc = cv2.VideoWriter_fourcc(*"XVID")
        if output_path.endswith(".mp4"):
            output_path = output_path.replace(".mp4", ".avi")
        writer = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
        print("Note: ffmpeg not found. Using XVID codec (.avi format).")

    # Open CSV file for writing detections
    csv_file = open(csv_path, 'w', newline='')
    csv_writer = csv.writer(csv_file)
    csv_writer.writerow(['frame_idx', 'detection_id', 'x', 'y', 'width', 'height', 'confidence'])

    # Global statistics tracking
    all_global_ids = set()
    objects_per_frame = []
    total_detections = 0

    # Cross-chunk state: stores detections from previous chunk's last frame
    # Each detection has: global_id, box_xywh (relative), mask
    prev_chunk_detections = []

    # Global ID counter (maintains consistent IDs across entire video)
    next_global_id = 0

    # Process each chunk
    for chunk_idx in range(num_chunks):
        chunk_start = chunk_idx * chunk_size
        chunk_end = min((chunk_idx + 1) * chunk_size, total_frames)
        chunk_frame_count = chunk_end - chunk_start

        print(f"\n{'='*60}")
        print(f"CHUNK {chunk_idx + 1}/{num_chunks} (frames {chunk_start}-{chunk_end - 1})")
        print(f"{'='*60}")

        # Extract chunk frames to temporary folder
        extract_chunk_frames(video_path, chunk_start, chunk_end, temp_chunk_dir)

        # Start a new session for this chunk
        response = predictor.handle_request(
            request=dict(
                type="start_session",
                resource_path=temp_chunk_dir,
            )
        )
        session_id = response["session_id"]

        # Reset session
        _ = predictor.handle_request(
            request=dict(
                type="reset_session",
                session_id=session_id,
            )
        )

        # ID mapping for this chunk: local_id -> global_id
        chunk_id_mapping = {}

        if chunk_idx == 0 or ALWAYS_TEXT_PROMPT:
            # ============================================================
            # FIRST CHUNK: Use text prompt to detect objects
            # Try multiple frames forward, then backtrack from end if needed
            # ============================================================
            print(f"Using TEXT PROMPT: '{prompt_text}'")

            # Expected object count (from previous chunk, or at least 1)
            expected_count = len(prev_chunk_detections) if prev_chunk_detections else 1
            best_output = None
            best_frame = 0
            best_count = 0
            detection_success = False
            final_frame = 0

            # Forward search: try frames from the start
            forward_limit = min(MAX_DETECTION_ATTEMPTS, chunk_frame_count)
            print(f"Forward search (frames 0 to {forward_limit - 1})...")
            for attempt_frame in range(forward_limit):
                response = predictor.handle_request(
                    request=dict(
                        type="add_prompt",
                        session_id=session_id,
                        frame_index=attempt_frame,
                        text=prompt_text,
                    )
                )
                initial_output = response["outputs"]
                num_detected = len(initial_output["out_obj_ids"])

                # Track best detection so far
                if num_detected > best_count:
                    best_output = initial_output
                    best_frame = attempt_frame
                    best_count = num_detected

                # If we found enough objects, use this frame
                if num_detected >= expected_count:
                    print(f"Detected {num_detected} object(s) on frame {attempt_frame}")
                    detection_success = True
                    final_frame = attempt_frame
                    break
                else:
                    print(f"Frame {attempt_frame}: only {num_detected} objects (expected {expected_count}), trying next frame...")
                    _ = predictor.handle_request(
                        request=dict(type="reset_session", session_id=session_id)
                    )

            # Backtrack search: try frames from the end if forward search failed
            if not detection_success and best_count < expected_count:
                backtrack_start = chunk_frame_count - 1
                backtrack_end = max(forward_limit, chunk_frame_count - MAX_DETECTION_ATTEMPTS)
                print(f"\nBacktrack search (frames {backtrack_start} to {backtrack_end})...")
                _ = predictor.handle_request(
                    request=dict(type="reset_session", session_id=session_id)
                )

                for attempt_frame in range(backtrack_start, backtrack_end - 1, -1):
                    response = predictor.handle_request(
                        request=dict(
                            type="add_prompt",
                            session_id=session_id,
                            frame_index=attempt_frame,
                            text=prompt_text,
                        )
                    )
                    initial_output = response["outputs"]
                    num_detected = len(initial_output["out_obj_ids"])

                    # Track best detection so far
                    if num_detected > best_count:
                        best_output = initial_output
                        best_frame = attempt_frame
                        best_count = num_detected

                    # If we found enough objects, use this frame
                    if num_detected >= expected_count:
                        print(f"Detected {num_detected} object(s) on frame {attempt_frame} (backtrack)")
                        detection_success = True
                        final_frame = attempt_frame
                        break
                    else:
                        print(f"Frame {attempt_frame}: only {num_detected} objects (expected {expected_count}), trying previous frame...")
                        _ = predictor.handle_request(
                            request=dict(type="reset_session", session_id=session_id)
                        )

            # If still no success, use the best detection we found
            if not detection_success:
                if best_output is not None and best_count > 0:
                    print(f"\nUsing best detection found: {best_count} object(s) on frame {best_frame}")
                    _ = predictor.handle_request(
                        request=dict(type="reset_session", session_id=session_id)
                    )
                    response = predictor.handle_request(
                        request=dict(
                            type="add_prompt",
                            session_id=session_id,
                            frame_index=best_frame,
                            text=prompt_text,
                        )
                    )
                    initial_output = response["outputs"]
                    final_frame = best_frame

            num_objects = len(initial_output["out_obj_ids"])
            print(f"Final detection: {num_objects} object(s) on frame {final_frame}")

            # Assign global IDs to detected objects
            for i, local_id in enumerate(initial_output["out_obj_ids"]):
                chunk_id_mapping[int(local_id)] = next_global_id
                next_global_id += 1

        else:
            # ============================================================
            # SUBSEQUENT CHUNKS: Use bounding boxes from previous chunk
            # ============================================================
            print(f"Using BOUNDING BOXES from previous chunk ({len(prev_chunk_detections)} objects)")

            if prev_chunk_detections:
                # SAM3 only allows one box per add_prompt call
                # Track seen local IDs to identify the new one after each call
                seen_local_ids = set()

                for det in prev_chunk_detections:
                    global_id = det['global_id']
                    box_xywh = det['box_xywh']

                    box_list = [[float(x) for x in box_xywh]]
                    box_labels = [1]

                    response = predictor.handle_request(
                        request=dict(
                            type="add_prompt",
                            session_id=session_id,
                            frame_index=0,
                            bounding_boxes=box_list,
                            bounding_box_labels=box_labels,
                        )
                    )

                    # Find the NEW local_id (the one we haven't seen yet)
                    returned_ids = response["outputs"]["out_obj_ids"]
                    new_local_id = None
                    for lid in returned_ids:
                        lid = int(lid)
                        if lid not in seen_local_ids:
                            new_local_id = lid
                            seen_local_ids.add(lid)
                            break

                    if new_local_id is not None:
                        chunk_id_mapping[new_local_id] = global_id
                        print(f"  Mapped local_id {new_local_id} -> global_id {global_id}: box={box_list[0]}")
                    else:
                        print(f"  WARNING: Could not find new local_id for global_id {global_id}")

                print(f"Initialized {len(chunk_id_mapping)} objects from previous chunk")
            else:
                # No previous detections - fall back to text prompt with retry + backtrack
                print(f"No previous detections, falling back to text prompt: '{prompt_text}'")

                best_output = None
                best_frame = 0
                best_count = 0
                detection_success = False

                # Forward search
                forward_limit = min(MAX_DETECTION_ATTEMPTS, chunk_frame_count)
                for attempt_frame in range(forward_limit):
                    response = predictor.handle_request(
                        request=dict(
                            type="add_prompt",
                            session_id=session_id,
                            frame_index=attempt_frame,
                            text=prompt_text,
                        )
                    )
                    initial_output = response["outputs"]
                    num_detected = len(initial_output["out_obj_ids"])

                    if num_detected > best_count:
                        best_output = initial_output
                        best_frame = attempt_frame
                        best_count = num_detected

                    if num_detected >= 1:
                        print(f"Detected {num_detected} object(s) on frame {attempt_frame}")
                        detection_success = True
                        break
                    else:
                        print(f"Frame {attempt_frame}: no objects detected, trying next frame...")
                        _ = predictor.handle_request(
                            request=dict(type="reset_session", session_id=session_id)
                        )

                # Backtrack search if forward failed
                if not detection_success and best_count < 1:
                    backtrack_start = chunk_frame_count - 1
                    backtrack_end = max(forward_limit, chunk_frame_count - MAX_DETECTION_ATTEMPTS)
                    print(f"Backtrack search (frames {backtrack_start} to {backtrack_end})...")
                    _ = predictor.handle_request(
                        request=dict(type="reset_session", session_id=session_id)
                    )

                    for attempt_frame in range(backtrack_start, backtrack_end - 1, -1):
                        response = predictor.handle_request(
                            request=dict(
                                type="add_prompt",
                                session_id=session_id,
                                frame_index=attempt_frame,
                                text=prompt_text,
                            )
                        )
                        initial_output = response["outputs"]
                        num_detected = len(initial_output["out_obj_ids"])

                        if num_detected > best_count:
                            best_output = initial_output
                            best_frame = attempt_frame
                            best_count = num_detected

                        if num_detected >= 1:
                            print(f"Detected {num_detected} object(s) on frame {attempt_frame} (backtrack)")
                            detection_success = True
                            break
                        else:
                            print(f"Frame {attempt_frame}: no objects detected, trying previous frame...")
                            _ = predictor.handle_request(
                                request=dict(type="reset_session", session_id=session_id)
                            )

                # Use best if no success
                if not detection_success and best_output is not None and best_count > 0:
                    print(f"Using best detection: {best_count} object(s) on frame {best_frame}")
                    _ = predictor.handle_request(
                        request=dict(type="reset_session", session_id=session_id)
                    )
                    response = predictor.handle_request(
                        request=dict(
                            type="add_prompt",
                            session_id=session_id,
                            frame_index=best_frame,
                            text=prompt_text,
                        )
                    )
                    initial_output = response["outputs"]

                for i, local_id in enumerate(initial_output["out_obj_ids"]):
                    chunk_id_mapping[int(local_id)] = next_global_id
                    next_global_id += 1

        # Propagate through this chunk
        chunk_last_frame_outputs = None
        frames_processed_in_chunk = 0

        for response in tqdm(
            predictor.handle_stream_request(
                request=dict(type="propagate_in_video", session_id=session_id)
            ),
            total=chunk_frame_count,
            desc=f"Chunk {chunk_idx + 1}/{num_chunks}"
        ):
            relative_frame_idx = response["frame_index"]
            absolute_frame_idx = chunk_start + relative_frame_idx
            outputs = response["outputs"]

            # Check for any new objects (shouldn't happen with box prompts, but just in case)
            for local_id in outputs["out_obj_ids"]:
                local_id = int(local_id)
                if local_id not in chunk_id_mapping:
                    chunk_id_mapping[local_id] = next_global_id
                    next_global_id += 1

            # Track statistics using global IDs
            global_ids = [chunk_id_mapping.get(int(lid), int(lid)) for lid in outputs["out_obj_ids"]]
            all_global_ids.update(global_ids)
            objects_per_frame.append(len(global_ids))

            # Write detections to CSV with global IDs
            for i in range(len(outputs["out_obj_ids"])):
                local_id = int(outputs["out_obj_ids"][i])
                global_id = chunk_id_mapping.get(local_id, local_id)
                box_xywh = outputs["out_boxes_xywh"][i]
                prob = outputs["out_probs"][i]

                x_rel, y_rel, w_rel, h_rel = box_xywh
                x_abs = int(x_rel * width)
                y_abs = int(y_rel * height)
                w_abs = int(w_rel * width)
                h_abs = int(h_rel * height)

                csv_writer.writerow([
                    absolute_frame_idx,
                    global_id,
                    x_abs,
                    y_abs,
                    w_abs,
                    h_abs,
                    f"{prob:.4f}" if prob is not None else ""
                ])
                total_detections += 1

            # Load frame and render
            chunk_frame_path = os.path.join(temp_chunk_dir, f"{relative_frame_idx:06d}.jpg")
            img = cv2.imread(chunk_frame_path)
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            overlay = render_frame_with_bbox(
                img, outputs,
                frame_idx=absolute_frame_idx,
                prompt_text=prompt_text,
                alpha=alpha,
                id_mapping=chunk_id_mapping
            )
            writer.write(cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR))

            # Store last frame outputs
            chunk_last_frame_outputs = outputs
            frames_processed_in_chunk += 1

        # Store detections from last frame for next chunk
        prev_chunk_detections = []
        if chunk_last_frame_outputs is not None:
            for i in range(len(chunk_last_frame_outputs["out_obj_ids"])):
                local_id = int(chunk_last_frame_outputs["out_obj_ids"][i])
                global_id = chunk_id_mapping.get(local_id, local_id)
                box_xywh = chunk_last_frame_outputs["out_boxes_xywh"][i]
                mask = chunk_last_frame_outputs["out_binary_masks"][i]

                # Resize mask to full resolution if needed
                if mask.shape != (height, width):
                    mask = cv2.resize(mask.astype(np.float32), (width, height), interpolation=cv2.INTER_NEAREST)

                prev_chunk_detections.append({
                    'global_id': global_id,
                    'box_xywh': box_xywh,
                    'mask': mask,
                })

        print(f"Chunk complete: {frames_processed_in_chunk} frames processed")
        print(f"Objects to carry forward: {len(prev_chunk_detections)}")

        # Close session
        _ = predictor.handle_request(
            request=dict(
                type="close_session",
                session_id=session_id,
            )
        )

        # Clear GPU memory
        gc.collect()
        torch.cuda.empty_cache()

        # Delete temporary frames
        if os.path.exists(temp_chunk_dir):
            shutil.rmtree(temp_chunk_dir)

    writer.release()
    csv_file.close()

    # Final cleanup
    if os.path.exists(temp_chunk_dir):
        shutil.rmtree(temp_chunk_dir)

    # Re-encode with ffmpeg if available
    if ffmpeg_available:
        import subprocess
        print("\nRe-encoding video with ffmpeg...")
        result = subprocess.run(
            ["ffmpeg", "-y", "-i", temp_video_path, "-c:v", "libx264", "-preset", "fast", output_path],
            capture_output=True
        )
        if result.returncode == 0:
            os.remove(temp_video_path)
        else:
            os.rename(temp_video_path, output_path)
            print("(saved without re-encoding)")

    print(f"\nVideo saved to: {output_path}")
    print(f"CSV saved to: {csv_path} ({total_detections} detections)")

    # Return statistics
    stats = {
        "total_frames": len(objects_per_frame),
        "total_detections": total_detections,
        "unique_objects": len(all_global_ids),
        "object_ids": sorted(list(all_global_ids)),
        "avg_objects_per_frame": np.mean(objects_per_frame) if objects_per_frame else 0,
        "min_objects_per_frame": int(np.min(objects_per_frame)) if objects_per_frame else 0,
        "max_objects_per_frame": int(np.max(objects_per_frame)) if objects_per_frame else 0,
        "objects_per_frame": objects_per_frame,
        "num_chunks": num_chunks,
        "chunk_size": chunk_size,
    }

    return output_path, csv_path, stats


# =============================================================================
# 6. Run Tracking
# =============================================================================

# Create frame reader
frame_reader = VideoFrameReader(VIDEO_PATH)
print(f"Total frames: {len(frame_reader)}")

# Run tracking
output_path, csv_path, stats = track_video_with_bbox_continuity(
    predictor=predictor,
    video_path=VIDEO_PATH,
    frame_reader=frame_reader,
    output_path=OUTPUT_VIDEO_PATH,
    csv_path=OUTPUT_CSV_PATH,
    prompt_text=PROMPT_TEXT,
    chunk_size=CHUNK_SIZE,
    alpha=MASK_ALPHA,
    fps=OUTPUT_FPS
)

# Force garbage collection
gc.collect()
torch.cuda.empty_cache()

# =============================================================================
# 7. Summary and Statistics
# =============================================================================

print(f"\nOutput video: {output_path}")
print(f"Output CSV: {csv_path}")

# Preview CSV
print("\nCSV Preview (first 10 rows):")
print("-" * 60)
with open(csv_path, 'r') as f:
    for i, line in enumerate(f):
        if i < 11:
            print(line.strip())
        else:
            print("...")
            break

# Summary
print("\n" + "=" * 60)
print("TRACKING SUMMARY")
print("=" * 60)
print(f"Text Prompt (first chunk only): '{PROMPT_TEXT}'")
print(f"Input Video: {VIDEO_PATH}")
print("-" * 60)
print("CHUNKED PROCESSING:")
print(f"  Chunk Size: {stats.get('chunk_size', CHUNK_SIZE)} frames")
print(f"  Number of Chunks: {stats.get('num_chunks', 'N/A')}")
print("-" * 60)
print("OUTPUT FILES:")
print(f"  Video: {output_path}")
print(f"  CSV:   {csv_path}")
print("-" * 60)
print("STATISTICS:")
print(f"  Total Frames Processed: {stats['total_frames']}")
print(f"  Total Detections (rows in CSV): {stats['total_detections']}")
print(f"  Unique Objects Tracked: {stats['unique_objects']}")
print(f"  Object IDs: {stats['object_ids']}")
print(f"  Avg Objects per Frame: {stats['avg_objects_per_frame']:.2f}")
print(f"  Min Objects per Frame: {stats['min_objects_per_frame']}")
print(f"  Max Objects per Frame: {stats['max_objects_per_frame']}")
print("=" * 60)

# Plot objects per frame
if stats['objects_per_frame']:
    frame_indices = list(range(len(stats['objects_per_frame'])))
    objects_count = stats['objects_per_frame']

    plt.figure(figsize=(12, 4))
    plt.plot(frame_indices, objects_count, 'b-', linewidth=1)
    plt.fill_between(frame_indices, objects_count, alpha=0.3)
    plt.xlabel('Frame Index')
    plt.ylabel('Number of Objects')
    plt.title(f"Objects Tracked per Frame")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.show()

# Cleanup
gc.collect()
torch.cuda.empty_cache()
print("\nProcessing complete. GPU memory cleared.")
