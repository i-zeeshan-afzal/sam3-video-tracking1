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
    end_frame: Optional[int] = None
    boxes: List[BoundingBox]
    text_prompt: Optional[str] = None
    chunk_size: int = 500


class TrackResponse(BaseModel):
    """Response when tracking is started."""
    task_id: str


# Export request/response
class SegmentClickRequest(BaseModel):
    """Request to segment an object by clicking on it."""
    video_id: str
    frame_index: int
    x: float  # absolute pixel x
    y: float  # absolute pixel y
    obj_id: int  # track ID assigned by frontend


class SegmentClickResponse(BaseModel):
    """Response with the segmented object's bounding box."""
    obj_id: int
    box: BoundingBox
    confidence: float


class ExportVideoRequest(BaseModel):
    """Request to export annotated video."""
    include_masks: bool = False
    start_frame: Optional[int] = None
    end_frame: Optional[int] = None


class ExportResponse(BaseModel):
    """Response when export task is started."""
    task_id: str
