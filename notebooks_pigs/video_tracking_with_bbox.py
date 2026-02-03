"""
Video Tracking with Prompt-Based Segmentation and Bounding Boxes

This script demonstrates how to:
- Take a user text prompt and input video
- Track and segment objects matching the prompt across all frames
- Draw bounding boxes around each detection
- Save the output video with visualizations

Memory-efficient: Uses streaming approach suitable for long videos.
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
VIDEO_PATH = "B2_C1_D1_4270_4256_corrected.mp4"  # Change this to your video path

# Text prompt describing the object(s) to track
PROMPT_TEXT = "pig"  # Change this to your desired prompt (e.g., "car", "dog", "ball")

# Output paths
OUTPUT_VIDEO_PATH = "output_short_video.mp4"
OUTPUT_CSV_PATH = "short_detections.csv"  # CSV file with detection data

# Visualization settings
VIS_FRAME_STRIDE = 30  # Show visualization every N frames
OUTPUT_FPS = 24  # Output video FPS
MASK_ALPHA = 0.5  # Transparency of mask overlay (0-1)

# Chunked processing settings (to avoid OOM on long videos)
CHUNK_SIZE = 500  # Number of frames per chunk (adjust based on GPU memory)
IOU_THRESHOLD = 0.3  # Minimum IoU to match objects across chunks

# ===============================================

# Use sample video from SAM3 assets if VIDEO_PATH doesn't exist
if not os.path.exists(VIDEO_PATH):
    import sam3
    sam3_root = os.path.join(os.path.dirname(sam3.__file__), "..")
    sample_video = os.path.join(sam3_root, "assets/videos/0001")
    if os.path.exists(sample_video):
        VIDEO_PATH = sample_video
        print(f"Using sample video from SAM3 assets: {VIDEO_PATH}")
    else:
        print(f"Warning: VIDEO_PATH '{VIDEO_PATH}' not found. Please provide a valid video path.")

# =============================================================================
# 3. Build SAM3 Video Predictor
# =============================================================================

# Use all available GPUs
gpus_to_use = range(torch.cuda.device_count())
# Or use a single GPU:
# gpus_to_use = [0]

print(f"Using GPUs: {list(gpus_to_use)}")

# Build the video predictor
predictor = build_sam3_video_predictor(gpus_to_use=gpus_to_use)
print("Model loaded successfully!")

# =============================================================================
# 4. Load Video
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
            # Get video info without loading all frames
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
            # JPEG folder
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
        """Get a single frame by index (loads on-demand)."""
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
    """
    Extract a chunk of frames from video to a temporary JPEG folder.
    SAM3 loads entire video into memory, so we must extract chunks to separate folders.

    Args:
        video_path: Path to the video file
        chunk_start: First frame index (inclusive)
        chunk_end: Last frame index (exclusive)
        temp_dir: Directory to save extracted frames

    Returns:
        Path to the temporary folder containing extracted frames
    """
    # Clean up if exists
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
        # Save as JPEG with frame number (relative to chunk, starting from 0)
        frame_path = os.path.join(temp_dir, f"{i:06d}.jpg")
        cv2.imwrite(frame_path, frame)

    cap.release()
    return temp_dir


# Create frame reader (does NOT load all frames into memory)
frame_reader = VideoFrameReader(VIDEO_PATH)
print(f"Total frames: {len(frame_reader)}")

# Display first frame
first_frame = frame_reader[0]
plt.figure(figsize=(10, 6))
plt.imshow(first_frame)
plt.title(f"First Frame - Size: {first_frame.shape[1]}x{first_frame.shape[0]}")
plt.axis('off')
plt.show()
del first_frame  # Free memory

# =============================================================================
# 5. Display First Frame Preview
# =============================================================================

# Show the first frame before processing
print(f"Video loaded: {len(frame_reader)} frames")
print(f"Will process in chunks of {CHUNK_SIZE} frames to avoid OOM errors")

# =============================================================================
# 7. Propagate Through Video and Save Output
# =============================================================================

def compute_iou(box1, box2):
    """
    Compute IoU between two boxes in xywh format (relative coordinates 0-1).

    Args:
        box1, box2: [x, y, w, h] where x,y is top-left corner

    Returns:
        IoU score (0-1)
    """
    x1, y1, w1, h1 = box1
    x2, y2, w2, h2 = box2

    # Convert to x1, y1, x2, y2 format
    box1_x1, box1_y1 = x1, y1
    box1_x2, box1_y2 = x1 + w1, y1 + h1
    box2_x1, box2_y1 = x2, y2
    box2_x2, box2_y2 = x2 + w2, y2 + h2

    # Compute intersection
    inter_x1 = max(box1_x1, box2_x1)
    inter_y1 = max(box1_y1, box2_y1)
    inter_x2 = min(box1_x2, box2_x2)
    inter_y2 = min(box1_y2, box2_y2)

    if inter_x2 <= inter_x1 or inter_y2 <= inter_y1:
        return 0.0

    inter_area = (inter_x2 - inter_x1) * (inter_y2 - inter_y1)

    # Compute union
    box1_area = w1 * h1
    box2_area = w2 * h2
    union_area = box1_area + box2_area - inter_area

    if union_area <= 0:
        return 0.0

    return inter_area / union_area


def match_detections_across_chunks(prev_detections, curr_detections, iou_threshold=0.3):
    """
    Match detections from previous chunk's last frame to current chunk's first frame.
    Uses Hungarian algorithm (greedy approximation) based on IoU.

    Args:
        prev_detections: List of dicts with 'global_id', 'box_xywh', 'mask'
        curr_detections: List of dicts with 'local_id', 'box_xywh', 'mask'
        iou_threshold: Minimum IoU to consider a match

    Returns:
        id_mapping: dict mapping local_id -> global_id for matched objects
        next_global_id: next available global ID for unmatched objects
    """
    if not prev_detections or not curr_detections:
        return {}, max([d['global_id'] for d in prev_detections], default=-1) + 1

    # Compute IoU matrix
    iou_matrix = np.zeros((len(curr_detections), len(prev_detections)))
    for i, curr in enumerate(curr_detections):
        for j, prev in enumerate(prev_detections):
            iou_matrix[i, j] = compute_iou(curr['box_xywh'], prev['box_xywh'])

    # Greedy matching (highest IoU first)
    id_mapping = {}
    used_prev = set()
    used_curr = set()

    # Sort all pairs by IoU descending
    pairs = []
    for i in range(len(curr_detections)):
        for j in range(len(prev_detections)):
            if iou_matrix[i, j] >= iou_threshold:
                pairs.append((iou_matrix[i, j], i, j))
    pairs.sort(reverse=True)

    for iou, curr_idx, prev_idx in pairs:
        if curr_idx in used_curr or prev_idx in used_prev:
            continue
        local_id = curr_detections[curr_idx]['local_id']
        global_id = prev_detections[prev_idx]['global_id']
        id_mapping[local_id] = global_id
        used_curr.add(curr_idx)
        used_prev.add(prev_idx)

    # Find next available global ID
    max_global_id = max([d['global_id'] for d in prev_detections], default=-1)
    next_global_id = max_global_id + 1

    return id_mapping, next_global_id


def get_mask_centroid(mask):
    """Get the centroid of a binary mask."""
    if mask.sum() == 0:
        return None
    y_coords, x_coords = np.where(mask > 0.5)
    return (x_coords.mean(), y_coords.mean())


def render_frame_with_bbox(img, outputs, frame_idx=None, prompt_text="", alpha=0.5, id_mapping=None):
    """
    Render a frame with masks and bounding boxes.

    Args:
        img: np.ndarray, shape (H, W, 3), RGB image
        outputs: dict with keys: out_boxes_xywh, out_probs, out_obj_ids, out_binary_masks
        frame_idx: int or None, for overlaying frame index text
        prompt_text: str, the tracking prompt text
        alpha: float, mask overlay transparency
        id_mapping: dict mapping local obj_id -> global obj_id (for cross-chunk consistency)

    Returns:
        overlay: np.ndarray, shape (H, W, 3), uint8
    """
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


def propagate_and_save_video_chunked(
    predictor,
    video_path,
    frame_reader,
    output_path,
    csv_path,
    prompt_text,
    chunk_size=500,
    iou_threshold=0.3,
    alpha=0.5,
    fps=24
):
    """
    Process video in chunks to avoid OOM errors on long videos.
    Extracts frames to temporary folders since SAM3 loads entire video into memory.
    Maintains consistent object IDs across chunks using point prompts from previous chunk.

    Args:
        predictor: SAM3 video predictor
        video_path: Path to the video file
        frame_reader: VideoFrameReader instance
        output_path: Path to save output video
        csv_path: Path to save CSV with detection data
        prompt_text: Text prompt used for tracking
        chunk_size: Number of frames per chunk
        iou_threshold: Minimum IoU to match objects across chunks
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

    print(f"Processing video: {width}x{height} @ {fps}fps")
    print(f"Total frames: {total_frames}")
    print(f"Chunk size: {chunk_size} frames")
    print(f"Number of chunks: {num_chunks}")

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

    # Cross-chunk state
    prev_chunk_last_frame_detections = []  # Detections from previous chunk's last frame
    next_global_id = 0  # Next available global ID

    # Process each chunk
    for chunk_idx in range(num_chunks):
        chunk_start = chunk_idx * chunk_size
        chunk_end = min((chunk_idx + 1) * chunk_size, total_frames)
        chunk_frame_count = chunk_end - chunk_start

        print(f"\n{'='*60}")
        print(f"Processing chunk {chunk_idx + 1}/{num_chunks} (frames {chunk_start}-{chunk_end - 1})")
        print(f"{'='*60}")

        # Extract chunk frames to temporary folder
        # SAM3 loads entire video into memory, so we must use separate folders per chunk
        extract_chunk_frames(video_path, chunk_start, chunk_end, temp_chunk_dir)

        # Start a new session pointing to the temporary frame folder
        response = predictor.handle_request(
            request=dict(
                type="start_session",
                resource_path=temp_chunk_dir,  # Point to temp folder, not video file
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

        # Initialize tracking for this chunk using text prompt
        # Then match detected objects to previous chunk's objects using IoU
        print(f"Adding text prompt: '{prompt_text}'")
        response = predictor.handle_request(
            request=dict(
                type="add_prompt",
                session_id=session_id,
                frame_index=0,  # First frame of this chunk
                text=prompt_text,
            )
        )
        initial_output = response["outputs"]
        num_objects = len(initial_output["out_obj_ids"])
        print(f"Detected {num_objects} object(s) matching '{prompt_text}'")

        # Build ID mapping for this chunk
        chunk_id_mapping = {}

        if chunk_idx == 0:
            # First chunk: assign new global IDs
            for i, local_id in enumerate(initial_output["out_obj_ids"]):
                chunk_id_mapping[int(local_id)] = next_global_id
                next_global_id += 1
        else:
            # Subsequent chunks: match to previous chunk's detections using IoU
            print(f"Matching {num_objects} detections to {len(prev_chunk_last_frame_detections)} previous objects...")

            if prev_chunk_last_frame_detections and num_objects > 0:
                # Build current detections list
                curr_detections = []
                for i in range(len(initial_output["out_obj_ids"])):
                    curr_detections.append({
                        'local_id': int(initial_output["out_obj_ids"][i]),
                        'box_xywh': initial_output["out_boxes_xywh"][i],
                    })

                # Match using IoU
                id_mapping, next_global_id = match_detections_across_chunks(
                    prev_chunk_last_frame_detections,
                    curr_detections,
                    iou_threshold
                )
                chunk_id_mapping.update(id_mapping)

                # Assign new global IDs to unmatched detections
                for det in curr_detections:
                    if det['local_id'] not in chunk_id_mapping:
                        chunk_id_mapping[det['local_id']] = next_global_id
                        next_global_id += 1

                matched_count = len(id_mapping)
                new_count = num_objects - matched_count
                print(f"Matched {matched_count} objects, {new_count} new objects")
            else:
                # No previous detections or no current detections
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

            # Check for new objects that weren't in our mapping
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

            # Load frame from temporary chunk folder (using relative index)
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

            # Store last frame outputs for cross-chunk matching
            chunk_last_frame_outputs = outputs
            frames_processed_in_chunk += 1

        # Store detections from last frame of this chunk for next chunk
        prev_chunk_last_frame_detections = []
        if chunk_last_frame_outputs is not None:
            for i in range(len(chunk_last_frame_outputs["out_obj_ids"])):
                local_id = int(chunk_last_frame_outputs["out_obj_ids"][i])
                global_id = chunk_id_mapping.get(local_id, local_id)
                box_xywh = chunk_last_frame_outputs["out_boxes_xywh"][i]
                mask = chunk_last_frame_outputs["out_binary_masks"][i]

                # Resize mask to full resolution if needed
                if mask.shape != (height, width):
                    mask = cv2.resize(mask.astype(np.float32), (width, height), interpolation=cv2.INTER_NEAREST)

                prev_chunk_last_frame_detections.append({
                    'global_id': global_id,
                    'box_xywh': box_xywh,
                    'mask': mask,
                })

        print(f"Chunk {chunk_idx + 1} complete: {frames_processed_in_chunk} frames, "
              f"{len(prev_chunk_last_frame_detections)} objects carried to next chunk")

        # Close this chunk's session
        _ = predictor.handle_request(
            request=dict(
                type="close_session",
                session_id=session_id,
            )
        )

        # Clear GPU memory between chunks
        gc.collect()
        torch.cuda.empty_cache()

        # Delete temporary chunk frames to free disk space
        if os.path.exists(temp_chunk_dir):
            shutil.rmtree(temp_chunk_dir)

    writer.release()
    csv_file.close()

    # Final cleanup of temp directory
    if os.path.exists(temp_chunk_dir):
        shutil.rmtree(temp_chunk_dir)

    # Re-encode with ffmpeg if available
    if ffmpeg_available:
        import subprocess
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

# Propagate through video in chunks to avoid OOM errors
# Each chunk is processed in a separate session, with object IDs maintained
# across chunks using the previous chunk's last frame detections
# Outputs: video file with visualizations + CSV file with detection data

output_path, csv_path, stats = propagate_and_save_video_chunked(
    predictor=predictor,
    video_path=VIDEO_PATH,
    frame_reader=frame_reader,
    output_path=OUTPUT_VIDEO_PATH,
    csv_path=OUTPUT_CSV_PATH,
    prompt_text=PROMPT_TEXT,
    chunk_size=CHUNK_SIZE,
    iou_threshold=IOU_THRESHOLD,
    alpha=MASK_ALPHA,
    fps=OUTPUT_FPS
)

# Force garbage collection after processing
gc.collect()
torch.cuda.empty_cache()

# =============================================================================
# 8. Output Files (Already Saved)
# =============================================================================

# Video and CSV were already saved during propagation (memory-efficient streaming approach)
# The output paths and statistics are available from the previous cell
print(f"Output video: {output_path}")
print(f"Output CSV: {csv_path}")

# Preview first few rows of CSV
print("\nCSV Preview (first 10 rows):")
print("-" * 60)
with open(csv_path, 'r') as f:
    for i, line in enumerate(f):
        if i < 11:  # header + 10 rows
            print(line.strip())
        else:
            print("...")
            break

# =============================================================================
# 9. Summary and Statistics
# =============================================================================

# Display tracking summary (stats were collected during propagation)
print("=" * 60)
print("TRACKING SUMMARY")
print("=" * 60)
print(f"Text Prompt: '{PROMPT_TEXT}'")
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

# Plot objects detected per frame
if stats['objects_per_frame']:
    frame_indices = list(range(len(stats['objects_per_frame'])))
    objects_count = stats['objects_per_frame']

    plt.figure(figsize=(12, 4))
    plt.plot(frame_indices, objects_count, 'b-', linewidth=1)
    plt.fill_between(frame_indices, objects_count, alpha=0.3)
    plt.xlabel('Frame Index')
    plt.ylabel('Number of Objects')
    plt.title(f"Objects Detected per Frame (Prompt: '{PROMPT_TEXT}')")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.show()
else:
    print("No frame statistics available.")

# =============================================================================
# 10. Cleanup
# =============================================================================

# Sessions are closed after each chunk in the chunked processing function
# Just ensure GPU memory is cleared
gc.collect()
torch.cuda.empty_cache()
print("Processing complete. GPU memory cleared.")