"""
Export service for CSV and annotated video generation.
"""

import os
import csv
import cv2
import asyncio
from pathlib import Path
from typing import Dict, List, Callable, Optional
from tqdm import tqdm

from config import get_track_color, SAM3_MASK_ALPHA
from models.detection import TrackingData, Detection
from utils.video_utils import (
    VideoFrameReader,
    render_frame_with_boxes,
    create_video_writer,
    reencode_with_ffmpeg,
)


class ExportService:
    """Service for exporting tracking results."""

    @staticmethod
    def export_csv(
        tracking_data: TrackingData,
        output_path: str,
        video_width: int,
        video_height: int,
        start_frame: Optional[int] = None,
        end_frame: Optional[int] = None,
    ) -> str:
        """
        Export tracking data to CSV file.

        Args:
            tracking_data: TrackingData object
            output_path: Path to save CSV file
            video_width: Video width (for coordinate context)
            video_height: Video height (for coordinate context)
            start_frame: Optional start frame filter (inclusive)
            end_frame: Optional end frame filter (inclusive)

        Returns:
            Path to the saved CSV file
        """
        with open(output_path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'frame_idx', 'track_id', 'x', 'y', 'width', 'height', 'confidence'
            ])

            # Get all frame indices and sort them
            frame_data = tracking_data.to_dict()
            for frame_idx in sorted(frame_data.keys()):
                if start_frame is not None and frame_idx < start_frame:
                    continue
                if end_frame is not None and frame_idx > end_frame:
                    continue
                detections = frame_data[frame_idx]
                for det in detections:
                    writer.writerow([
                        frame_idx,
                        det['track_id'],
                        int(det['x']),
                        int(det['y']),
                        int(det['width']),
                        int(det['height']),
                        f"{det['confidence']:.4f}",
                    ])

        return output_path

    @staticmethod
    async def export_annotated_video(
        video_path: str,
        tracking_data: TrackingData,
        output_path: str,
        progress_callback: Optional[Callable[[int, str], None]] = None,
        include_masks: bool = False,
        start_frame: Optional[int] = None,
        end_frame: Optional[int] = None,
    ) -> str:
        """
        Render annotated video with bounding boxes.

        Args:
            video_path: Path to original video
            tracking_data: TrackingData object
            output_path: Path to save annotated video
            progress_callback: Optional callback(percent, message)
            include_masks: Whether to include segmentation masks
            start_frame: Optional start frame (inclusive). None = 0.
            end_frame: Optional end frame (inclusive). None = last frame.

        Returns:
            Path to the saved video file
        """
        frame_reader = VideoFrameReader(video_path)
        total_frames = len(frame_reader)
        width, height = frame_reader.frame_size
        fps = frame_reader.fps

        effective_start = start_frame if start_frame is not None else 0
        effective_end = end_frame if end_frame is not None else total_frames - 1
        effective_end = min(effective_end, total_frames - 1)
        frames_to_export = effective_end - effective_start + 1

        # Create video writer
        writer, actual_path, needs_reencode = create_video_writer(
            output_path, width, height, fps
        )

        # Build color map for tracks
        track_ids = tracking_data.get_all_track_ids()
        colors = {tid: get_track_color(tid) for tid in track_ids}

        # Get all frame data
        frame_data = tracking_data.to_dict()

        try:
            for frame_idx in range(effective_start, effective_end + 1):
                # Read frame
                frame = frame_reader[frame_idx]
                if frame is None:
                    continue

                # Get detections for this frame (convert dict back to Detection objects)
                detections = []
                if frame_idx in frame_data:
                    for d in frame_data[frame_idx]:
                        detections.append(Detection(
                            track_id=d['track_id'],
                            x=d['x'],
                            y=d['y'],
                            width=d['width'],
                            height=d['height'],
                            confidence=d['confidence'],
                            frame_index=frame_idx,
                        ))

                # Render boxes on frame
                annotated = render_frame_with_boxes(
                    frame=frame,
                    detections=detections,
                    colors=colors,
                    line_width=2,
                    font_scale=0.6,
                    show_labels=True,
                    frame_number=frame_idx,
                )

                # Convert RGB to BGR for OpenCV
                annotated_bgr = cv2.cvtColor(annotated, cv2.COLOR_RGB2BGR)
                writer.write(annotated_bgr)

                # Report progress
                frames_done = frame_idx - effective_start
                if progress_callback and frames_done % 30 == 0:
                    percent = int((frames_done / max(frames_to_export, 1)) * 100)
                    await asyncio.sleep(0)  # Yield control
                    progress_callback(percent, f"Rendering frame {frames_done}/{frames_to_export}")

        finally:
            writer.release()

        # Re-encode if needed
        if needs_reencode:
            reencode_with_ffmpeg(actual_path, output_path)
        else:
            output_path = actual_path

        if progress_callback:
            progress_callback(100, "Video export complete")

        return output_path


# Global export service instance
export_service = ExportService()
