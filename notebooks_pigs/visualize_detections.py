"""
Visualize Detections from CSV on Video

This script overlays bounding box detections from a CSV file onto the original video.
Useful for reviewing tracking results without re-running the model.

Usage:
    python visualize_detections.py

Or modify the configuration section below.
"""

import os
import csv
import cv2
import shutil
import numpy as np
from tqdm import tqdm
from collections import defaultdict

# =============================================================================
# Configuration
# =============================================================================

# Input paths
VIDEO_PATH = "B2_C1_D1_4270_4256_corrected.mp4"  # Original video
CSV_PATH = "short_detections.csv"  # Detection CSV from tracking script

# Output path
OUTPUT_VIDEO_PATH = "visualized_detections.mp4"

# Visualization settings
OUTPUT_FPS = 24  # Output video FPS (use None to match source video)
BOX_THICKNESS = 2  # Bounding box line thickness
FONT_SCALE = 0.6  # Font size for labels
SHOW_CONFIDENCE = True  # Show confidence scores in labels
SHOW_FRAME_INFO = True  # Show frame number overlay

# Color palette for different object IDs (BGR format for OpenCV)
COLORS = [
    (255, 0, 0),      # Blue
    (0, 255, 0),      # Green
    (0, 0, 255),      # Red
    (255, 255, 0),    # Cyan
    (255, 0, 255),    # Magenta
    (0, 255, 255),    # Yellow
    (128, 0, 255),    # Orange
    (255, 128, 0),    # Sky blue
    (128, 255, 0),    # Lime
    (0, 128, 255),    # Orange-red
    (255, 0, 128),    # Pink
    (0, 255, 128),    # Spring green
]

# =============================================================================
# Functions
# =============================================================================

def load_detections_from_csv(csv_path):
    """
    Load detections from CSV file.

    Args:
        csv_path: Path to CSV file with columns:
                  frame_idx, detection_id, x, y, width, height, confidence

    Returns:
        dict: {frame_idx: [list of detection dicts]}
    """
    detections = defaultdict(list)

    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            frame_idx = int(row['frame_idx'])
            detection = {
                'id': int(row['detection_id']),
                'x': int(row['x']),
                'y': int(row['y']),
                'width': int(row['width']),
                'height': int(row['height']),
                'confidence': float(row['confidence']) if row['confidence'] else None,
            }
            detections[frame_idx].append(detection)

    return detections


def get_color_for_id(obj_id):
    """Get a consistent color for an object ID."""
    return COLORS[obj_id % len(COLORS)]


def draw_detections_on_frame(frame, detections, frame_idx=None, show_confidence=True, show_frame_info=True):
    """
    Draw bounding boxes and labels on a frame.

    Args:
        frame: BGR image (numpy array)
        detections: List of detection dicts for this frame
        frame_idx: Frame number (for overlay text)
        show_confidence: Whether to show confidence scores
        show_frame_info: Whether to show frame info overlay

    Returns:
        Annotated frame
    """
    annotated = frame.copy()
    height, width = frame.shape[:2]

    for det in detections:
        obj_id = det['id']
        x, y, w, h = det['x'], det['y'], det['width'], det['height']
        confidence = det['confidence']
        color = get_color_for_id(obj_id)

        # Draw bounding box
        cv2.rectangle(annotated, (x, y), (x + w, y + h), color, BOX_THICKNESS)

        # Prepare label text
        if show_confidence and confidence is not None:
            label = f"ID:{obj_id} ({confidence:.2f})"
        else:
            label = f"ID:{obj_id}"

        # Draw label background
        (text_w, text_h), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, FONT_SCALE, 2)
        label_y = max(0, y - 10)
        cv2.rectangle(annotated, (x, label_y - text_h - 5), (x + text_w + 5, label_y + 5), color, -1)

        # Draw label text
        cv2.putText(annotated, label, (x + 2, label_y), cv2.FONT_HERSHEY_SIMPLEX,
                    FONT_SCALE, (255, 255, 255), 2, cv2.LINE_AA)

    # Draw frame info overlay
    if show_frame_info and frame_idx is not None:
        info_text = f"Frame: {frame_idx} | Objects: {len(detections)}"
        cv2.putText(annotated, info_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                    0.8, (255, 255, 255), 2, cv2.LINE_AA)

    return annotated


def visualize_detections_on_video(video_path, csv_path, output_path, output_fps=None):
    """
    Overlay detections from CSV onto video and save result.

    Args:
        video_path: Path to input video
        csv_path: Path to detection CSV
        output_path: Path to save output video
        output_fps: Output FPS (None to use source video FPS)

    Returns:
        dict: Statistics about the visualization
    """
    # Load detections
    print(f"Loading detections from: {csv_path}")
    detections = load_detections_from_csv(csv_path)

    total_detections = sum(len(dets) for dets in detections.values())
    unique_ids = set()
    for dets in detections.values():
        for det in dets:
            unique_ids.add(det['id'])

    print(f"Loaded {total_detections} detections across {len(detections)} frames")
    print(f"Unique object IDs: {sorted(unique_ids)}")

    # Open video
    print(f"Opening video: {video_path}")
    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        raise ValueError(f"Could not open video: {video_path}")

    # Get video properties
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    source_fps = cap.get(cv2.CAP_PROP_FPS)
    frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    fps = output_fps if output_fps else source_fps

    print(f"Video: {frame_count} frames, {frame_width}x{frame_height}, {source_fps:.1f} fps")
    print(f"Output FPS: {fps}")

    # Setup video writer
    ffmpeg_available = shutil.which("ffmpeg") is not None

    if ffmpeg_available:
        temp_path = "temp_visualized.mp4"
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(temp_path, fourcc, fps, (frame_width, frame_height))
    else:
        fourcc = cv2.VideoWriter_fourcc(*"XVID")
        if output_path.endswith(".mp4"):
            output_path = output_path.replace(".mp4", ".avi")
        writer = cv2.VideoWriter(output_path, fourcc, fps, (frame_width, frame_height))
        print("Note: ffmpeg not found. Using XVID codec (.avi format).")

    # Process frames
    print(f"Processing {frame_count} frames...")
    frames_with_detections = 0

    for frame_idx in tqdm(range(frame_count), desc="Rendering"):
        ret, frame = cap.read()
        if not ret:
            break

        # Get detections for this frame
        frame_detections = detections.get(frame_idx, [])
        if frame_detections:
            frames_with_detections += 1

        # Draw detections
        annotated = draw_detections_on_frame(
            frame,
            frame_detections,
            frame_idx=frame_idx,
            show_confidence=SHOW_CONFIDENCE,
            show_frame_info=SHOW_FRAME_INFO
        )

        writer.write(annotated)

    cap.release()
    writer.release()

    # Re-encode with ffmpeg if available
    if ffmpeg_available:
        import subprocess
        print("Re-encoding with ffmpeg...")
        result = subprocess.run(
            ["ffmpeg", "-y", "-i", temp_path, "-c:v", "libx264", "-preset", "fast", output_path],
            capture_output=True
        )
        if result.returncode == 0:
            os.remove(temp_path)
        else:
            os.rename(temp_path, output_path)
            print("(saved without re-encoding)")

    print(f"\nOutput saved to: {output_path}")

    # Return statistics
    stats = {
        "total_frames": frame_count,
        "frames_with_detections": frames_with_detections,
        "total_detections": total_detections,
        "unique_objects": len(unique_ids),
        "object_ids": sorted(unique_ids),
    }

    return stats


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    # Check inputs exist
    if not os.path.exists(VIDEO_PATH):
        print(f"Error: Video not found: {VIDEO_PATH}")
        exit(1)

    if not os.path.exists(CSV_PATH):
        print(f"Error: CSV not found: {CSV_PATH}")
        exit(1)

    # Run visualization
    stats = visualize_detections_on_video(
        video_path=VIDEO_PATH,
        csv_path=CSV_PATH,
        output_path=OUTPUT_VIDEO_PATH,
        output_fps=OUTPUT_FPS
    )

    # Print summary
    print("\n" + "=" * 60)
    print("VISUALIZATION SUMMARY")
    print("=" * 60)
    print(f"Input Video: {VIDEO_PATH}")
    print(f"Input CSV: {CSV_PATH}")
    print(f"Output Video: {OUTPUT_VIDEO_PATH}")
    print("-" * 60)
    print(f"Total Frames: {stats['total_frames']}")
    print(f"Frames with Detections: {stats['frames_with_detections']}")
    print(f"Total Detections: {stats['total_detections']}")
    print(f"Unique Objects: {stats['unique_objects']}")
    print(f"Object IDs: {stats['object_ids']}")
    print("=" * 60)
