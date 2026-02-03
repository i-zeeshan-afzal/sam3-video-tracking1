"""
Pydantic schemas for API requests and responses.
"""

from typing import List, Optional
from pydantic import BaseModel, Field


# Video metadata
class VideoMetadata(BaseModel):
    """Video metadata returned after upload."""
    video_id: str
    file_name: str
    frame_count: int
    width: int
    height: int
    fps: float
    duration_seconds: float


# Bounding box
class BoundingBox(BaseModel):
    """Bounding box coordinates."""
    track_id: int
    x: float  # top-left x in absolute pixels
    y: float  # top-left y in absolute pixels
    width: float  # box width in absolute pixels
    height: float  # box height in absolute pixels


class BoundingBoxWithConfidence(BoundingBox):
    """Bounding box with confidence score."""
    confidence: float = Field(ge=0.0, le=1.0)


# Detection request/response
class DetectRequest(BaseModel):
    """Request to detect objects on a single frame."""
    video_id: str
    frame_index: int
    text_prompt: str


class DetectResponse(BaseModel):
    """Response with detected bounding boxes."""
    boxes: List[BoundingBoxWithConfidence]


# Tracking request/response
class TrackRequest(BaseModel):
    """Request to start tracking."""
    video_id: str
    start_frame: int = 0
    boxes: List[BoundingBox]
    text_prompt: Optional[str] = None
    chunk_size: int = 500


class TrackResponse(BaseModel):
    """Response when tracking is started."""
    task_id: str


# Retrack request (same structure as TrackRequest)
class RetrackRequest(TrackRequest):
    """Request to re-track from a specific frame."""
    pass


# Export request/response
class ExportVideoRequest(BaseModel):
    """Request to export annotated video."""
    include_masks: bool = False


class ExportResponse(BaseModel):
    """Response when export task is started."""
    task_id: str


class ExportCompleteResponse(BaseModel):
    """Response when export is complete."""
    download_url: str


# WebSocket message types
class TrackingFrameMessage(BaseModel):
    """WebSocket message for per-frame tracking result."""
    type: str = "tracking_frame"
    frame_index: int
    total_frames: int
    chunk_index: int
    total_chunks: int
    detections: List[BoundingBoxWithConfidence]


class ChunkCompleteMessage(BaseModel):
    """WebSocket message for chunk completion."""
    type: str = "chunk_complete"
    chunk_index: int
    total_chunks: int
    objects_carried: int


class TrackingCompleteMessage(BaseModel):
    """WebSocket message for tracking completion."""
    type: str = "tracking_complete"
    total_frames: int
    total_detections: int
    unique_tracks: int


class ExportProgressMessage(BaseModel):
    """WebSocket message for export progress."""
    type: str = "export_progress"
    percent: int
    message: str


class ExportCompleteMessage(BaseModel):
    """WebSocket message for export completion."""
    type: str = "export_complete"
    export_type: str  # "video" or "csv"
    download_url: str


class ErrorMessage(BaseModel):
    """WebSocket message for errors."""
    type: str = "error"
    message: str


# Track merge request
class TrackMergeRequest(BaseModel):
    """Request to merge tracks."""
    source_track_id: int
    target_track_id: int
