"""
Video processing utilities.
"""

import os
import glob
import shutil
import cv2
import numpy as np
from pathlib import Path
from typing import Optional, Tuple
from tqdm import tqdm


class VideoFrameReader:
    """Memory-efficient video frame reader that loads frames on-demand."""

    def __init__(self, video_path: str):
        self.video_path = video_path
        self.is_mp4 = isinstance(video_path, str) and video_path.endswith(".mp4")
        self._frame_count: Optional[int] = None
        self._frame_size: Optional[Tuple[int, int]] = None
        self._fps: Optional[float] = None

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
            self._fps = 24.0  # Default for JPEG folders

    def __len__(self) -> int:
        return self._frame_count or 0

    def __getitem__(self, idx: int) -> Optional[np.ndarray]:
        """Get a single frame by index (loads on-demand). Returns RGB array."""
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
                frame = cv2.imread(self.frame_files[idx])
                if frame is not None:
                    return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            return None

    def get_frame_jpeg(self, idx: int) -> Optional[bytes]:
        """Get frame as JPEG bytes."""
        frame = self[idx]
        if frame is not None:
            # Convert RGB back to BGR for cv2
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            _, buffer = cv2.imencode('.jpg', frame_bgr)
            return buffer.tobytes()
        return None

    @property
    def frame_count(self) -> int:
        return self._frame_count or 0

    @property
    def frame_size(self) -> Tuple[int, int]:
        """Returns (width, height)."""
        return self._frame_size or (0, 0)

    @property
    def width(self) -> int:
        return self._frame_size[0] if self._frame_size else 0

    @property
    def height(self) -> int:
        return self._frame_size[1] if self._frame_size else 0

    @property
    def fps(self) -> float:
        return self._fps if self._fps else 24.0

    @property
    def duration_seconds(self) -> float:
        if self._frame_count and self._fps:
            return self._frame_count / self._fps
        return 0.0


def extract_chunk_frames(
    video_path: str,
    chunk_start: int,
    chunk_end: int,
    temp_dir: str,
    show_progress: bool = True
) -> str:
    """
    Extract a chunk of frames from video to a temporary JPEG folder.
    SAM3 requires a directory of JPEG frames, not an MP4 file.

    Args:
        video_path: Path to the video file
        chunk_start: First frame index (inclusive)
        chunk_end: Last frame index (exclusive)
        temp_dir: Directory to save extracted frames
        show_progress: Whether to show progress bar

    Returns:
        Path to the temporary folder containing extracted frames
    """
    # Clean up if exists
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    os.makedirs(temp_dir, exist_ok=True)

    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, chunk_start)

    frame_range = range(chunk_end - chunk_start)
    if show_progress:
        frame_range = tqdm(frame_range, desc=f"Extracting frames {chunk_start}-{chunk_end-1}")

    for i in frame_range:
        ret, frame = cap.read()
        if not ret:
            break
        # Save as JPEG with frame number (relative to chunk, starting from 0)
        frame_path = os.path.join(temp_dir, f"{i:06d}.jpg")
        cv2.imwrite(frame_path, frame)

    cap.release()
    return temp_dir


def render_frame_with_boxes(
    frame: np.ndarray,
    detections: list,
    colors: dict,
    line_width: int = 2,
    font_scale: float = 0.6,
    show_labels: bool = True,
    frame_number: Optional[int] = None,
) -> np.ndarray:
    """
    Render bounding boxes on a frame.

    Args:
        frame: RGB numpy array
        detections: List of Detection objects
        colors: Dict mapping track_id to hex color string
        line_width: Box border width
        font_scale: Label font scale
        show_labels: Whether to show ID labels
        frame_number: Optional absolute frame number to display

    Returns:
        RGB numpy array with boxes drawn
    """
    overlay = frame.copy()

    # Draw frame number in top-left corner
    if frame_number is not None:
        frame_label = f"Frame: {frame_number}"
        fn_scale = font_scale * 1.2
        (fw, fh), _ = cv2.getTextSize(frame_label, cv2.FONT_HERSHEY_SIMPLEX, fn_scale, 2)
        padding = 8
        cv2.rectangle(
            overlay,
            (0, 0),
            (fw + padding * 2, fh + padding * 2),
            (0, 0, 0),
            -1,
        )
        cv2.putText(
            overlay,
            frame_label,
            (padding, fh + padding),
            cv2.FONT_HERSHEY_SIMPLEX,
            fn_scale,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    for det in detections:
        # Get color
        hex_color = colors.get(det.track_id, "#FF6B6B")
        # Convert hex to BGR
        r = int(hex_color[1:3], 16)
        g = int(hex_color[3:5], 16)
        b = int(hex_color[5:7], 16)
        color_bgr = (b, g, r)  # OpenCV uses BGR

        # Draw box (coordinates are in absolute pixels)
        x1, y1 = int(det.x), int(det.y)
        x2, y2 = int(det.x + det.width), int(det.y + det.height)

        cv2.rectangle(overlay, (x1, y1), (x2, y2), color_bgr, line_width)

        if show_labels:
            label = f"ID:{det.track_id}"
            if det.confidence:
                label += f" ({det.confidence:.2f})"

            (text_w, text_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 2)
            cv2.rectangle(
                overlay,
                (x1, max(0, y1 - text_h - 10)),
                (x1 + text_w, y1),
                color_bgr,
                -1
            )
            cv2.putText(
                overlay,
                label,
                (x1, max(text_h + 5, y1 - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                font_scale,
                (255, 255, 255),
                2,
                cv2.LINE_AA
            )

    return overlay


def create_video_writer(
    output_path: str,
    width: int,
    height: int,
    fps: float,
) -> Tuple[cv2.VideoWriter, str, bool]:
    """
    Create a video writer.

    Returns:
        Tuple of (writer, actual_output_path, needs_ffmpeg_reencode)
    """
    ffmpeg_available = shutil.which("ffmpeg") is not None

    if ffmpeg_available:
        temp_path = output_path.replace(".mp4", "_temp.mp4")
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(temp_path, fourcc, fps, (width, height))
        return writer, temp_path, True
    else:
        # Fall back to XVID/AVI
        if output_path.endswith(".mp4"):
            output_path = output_path.replace(".mp4", ".avi")
        fourcc = cv2.VideoWriter_fourcc(*"XVID")
        writer = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
        return writer, output_path, False


def reencode_with_ffmpeg(temp_path: str, output_path: str) -> bool:
    """
    Re-encode video with ffmpeg for H.264 compatibility.

    Returns:
        True if successful, False otherwise
    """
    import subprocess

    try:
        result = subprocess.run(
            ["ffmpeg", "-y", "-i", temp_path, "-c:v", "libx264", "-preset", "fast", output_path],
            capture_output=True,
            timeout=600  # 10 minute timeout
        )
        if result.returncode == 0:
            os.remove(temp_path)
            return True
        else:
            # Move temp file to output
            os.rename(temp_path, output_path)
            return False
    except Exception:
        os.rename(temp_path, output_path)
        return False
