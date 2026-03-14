"""
Detection and tracking data models.
"""

from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple
import numpy as np


@dataclass
class Detection:
    """Single detection on a frame."""
    track_id: int
    x: float  # absolute pixels
    y: float  # absolute pixels
    width: float  # absolute pixels
    height: float  # absolute pixels
    confidence: float
    frame_index: int
    mask: Optional[np.ndarray] = field(default=None, repr=False)

    def to_dict(self) -> dict:
        """Convert to dictionary (excludes mask)."""
        return {
            "track_id": int(self.track_id),
            "x": float(self.x),
            "y": float(self.y),
            "width": float(self.width),
            "height": float(self.height),
            "confidence": float(self.confidence),
        }

    def to_relative(self, video_width: int, video_height: int) -> "Detection":
        """Convert to relative coordinates (0-1)."""
        return Detection(
            track_id=self.track_id,
            x=self.x / video_width,
            y=self.y / video_height,
            width=self.width / video_width,
            height=self.height / video_height,
            confidence=self.confidence,
            frame_index=self.frame_index,
            mask=self.mask,
        )

    @classmethod
    def from_relative(
        cls,
        track_id: int,
        x_rel: float,
        y_rel: float,
        w_rel: float,
        h_rel: float,
        confidence: float,
        frame_index: int,
        video_width: int,
        video_height: int,
        mask: Optional[np.ndarray] = None,
    ) -> "Detection":
        """Create detection from relative coordinates."""
        return cls(
            track_id=track_id,
            x=x_rel * video_width,
            y=y_rel * video_height,
            width=w_rel * video_width,
            height=h_rel * video_height,
            confidence=confidence,
            frame_index=frame_index,
            mask=mask,
        )


@dataclass
class TrackInfo:
    """Information about a tracked object."""
    track_id: int
    color: str
    label: str
    frame_ranges: List[Tuple[int, int]]  # [(start, end), ...]
    total_detections: int

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "track_id": self.track_id,
            "color": self.color,
            "label": self.label,
            "frame_ranges": self.frame_ranges,
            "total_detections": self.total_detections,
        }


@dataclass
class FrameData:
    """Tracking data for a single frame."""
    frame_index: int
    detections: List[Detection]

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "frame_index": self.frame_index,
            "detections": [d.to_dict() for d in self.detections],
        }


class TrackingData:
    """Container for all tracking data."""

    def __init__(self):
        self._frames: Dict[int, List[Detection]] = {}
        self._track_ids: set = set()

    def add_detection(self, detection: Detection):
        """Add a detection to the tracking data."""
        if detection.frame_index not in self._frames:
            self._frames[detection.frame_index] = []
        self._frames[detection.frame_index].append(detection)
        self._track_ids.add(detection.track_id)

    def add_frame(self, frame_index: int, detections: List[Detection]):
        """Add all detections for a frame."""
        self._frames[frame_index] = detections
        for d in detections:
            self._track_ids.add(d.track_id)

    def get_frame(self, frame_index: int) -> List[Detection]:
        """Get detections for a frame."""
        return self._frames.get(frame_index, [])

    def get_all_track_ids(self) -> List[int]:
        """Get all unique track IDs."""
        return sorted(list(self._track_ids))

    def clear_from_frame(self, start_frame: int):
        """Clear all tracking data from start_frame onwards."""
        frames_to_delete = [f for f in self._frames.keys() if f >= start_frame]
        for f in frames_to_delete:
            del self._frames[f]
        # Recalculate track IDs
        self._track_ids = set()
        for detections in self._frames.values():
            for d in detections:
                self._track_ids.add(d.track_id)

    def merge_tracks(self, source_id: int, target_id: int):
        """Merge source track into target track."""
        for frame_index, detections in self._frames.items():
            for d in detections:
                if d.track_id == source_id:
                    d.track_id = target_id
        self._track_ids.discard(source_id)

    def merge_from(self, other: "TrackingData", start_frame: int, end_frame: int):
        """Merge tracking data from another TrackingData, replacing frames in [start_frame, end_frame]."""
        # Delete existing frames in the range
        frames_to_delete = [f for f in self._frames if start_frame <= f <= end_frame]
        for f in frames_to_delete:
            del self._frames[f]

        # Insert all frames from other
        for frame_index, detections in other._frames.items():
            self._frames[frame_index] = detections

        # Rebuild track IDs
        self._track_ids = set()
        for detections in self._frames.values():
            for d in detections:
                self._track_ids.add(d.track_id)

    def merge_tracks_in_range(self, source_id: int, target_id: int, start_frame: int, end_frame: int):
        """Rename source_id to target_id only within [start_frame, end_frame]."""
        for frame_index, detections in self._frames.items():
            if start_frame <= frame_index <= end_frame:
                for d in detections:
                    if d.track_id == source_id:
                        d.track_id = target_id

        # Rebuild track IDs
        self._track_ids = set()
        for detections in self._frames.values():
            for d in detections:
                self._track_ids.add(d.track_id)

    def get_track_info(self, track_id: int, color: str) -> TrackInfo:
        """Get info about a specific track."""
        frames_with_track = []
        total_detections = 0

        for frame_index, detections in sorted(self._frames.items()):
            for d in detections:
                if d.track_id == track_id:
                    frames_with_track.append(frame_index)
                    total_detections += 1

        # Convert to ranges
        frame_ranges = []
        if frames_with_track:
            start = frames_with_track[0]
            end = frames_with_track[0]
            for f in frames_with_track[1:]:
                if f == end + 1:
                    end = f
                else:
                    frame_ranges.append((start, end))
                    start = f
                    end = f
            frame_ranges.append((start, end))

        return TrackInfo(
            track_id=track_id,
            color=color,
            label=f"Track {track_id}",
            frame_ranges=frame_ranges,
            total_detections=total_detections,
        )

    def to_dict(self) -> Dict[int, List[dict]]:
        """Convert all tracking data to dictionary."""
        return {
            frame_index: [d.to_dict() for d in detections]
            for frame_index, detections in self._frames.items()
        }

    @property
    def total_frames(self) -> int:
        """Get total number of frames with detections."""
        return len(self._frames)

    @property
    def total_detections(self) -> int:
        """Get total number of detections."""
        return sum(len(d) for d in self._frames.values())

    @property
    def unique_tracks(self) -> int:
        """Get number of unique tracks."""
        return len(self._track_ids)
