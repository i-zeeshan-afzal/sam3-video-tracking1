"""
Tracking API router.
"""

import uuid
import asyncio
from pathlib import Path
from fastapi import APIRouter, HTTPException, BackgroundTasks

from config import get_session_dir, SAM3_CHUNK_SIZE
from models.schemas import (
    DetectRequest, DetectResponse,
    TrackRequest, TrackResponse,
    RetrackRequest,
    BoundingBoxWithConfidence,
)
from models.detection import TrackingData
from utils.video_utils import VideoFrameReader, extract_chunk_frames
from utils.cleanup import session_manager
from services.sam3_tracker import sam3_tracker

router = APIRouter()

# Store active tracking tasks
_tracking_tasks = {}


@router.post("/detect", response_model=DetectResponse)
async def detect_objects(request: DetectRequest):
    """
    Detect objects on a single frame using text prompt.
    Returns bounding boxes for detected objects.
    """
    session = session_manager.get_session(request.video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(request.video_id)

    video_path = session["video_path"]
    metadata = session["metadata"]

    # Validate frame index
    if request.frame_index < 0 or request.frame_index >= metadata["frame_count"]:
        raise HTTPException(status_code=400, detail="Frame index out of range")

    try:
        # Extract single frame to temp directory
        session_dir = get_session_dir(request.video_id)
        temp_dir = session_dir / "_temp_detect_frames"

        extract_chunk_frames(
            video_path,
            request.frame_index,
            request.frame_index + 1,
            str(temp_dir),
            show_progress=False,
        )

        # Detect objects
        detections = sam3_tracker.detect_objects(
            temp_frame_dir=str(temp_dir),
            text_prompt=request.text_prompt,
            frame_index=0,
        )

        # Convert to response format
        width = metadata["width"]
        height = metadata["height"]
        boxes = []

        for det in detections:
            box = det["box_xywh"]
            boxes.append(BoundingBoxWithConfidence(
                track_id=det["obj_id"],
                x=box[0] * width,
                y=box[1] * height,
                width=box[2] * width,
                height=box[3] * height,
                confidence=det["prob"],
            ))

        # Cleanup
        import shutil
        if temp_dir.exists():
            shutil.rmtree(temp_dir)

        return DetectResponse(boxes=boxes)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Detection failed: {str(e)}")


@router.post("/track", response_model=TrackResponse)
async def start_tracking(request: TrackRequest, background_tasks: BackgroundTasks):
    """
    Start tracking objects through the video.
    Results are streamed via WebSocket.
    """
    session = session_manager.get_session(request.video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(request.video_id)

    # Generate task ID
    task_id = str(uuid.uuid4())

    # Store task info
    _tracking_tasks[task_id] = {
        "video_id": request.video_id,
        "status": "pending",
        "start_frame": request.start_frame,
        "boxes": [b.model_dump() for b in request.boxes],
        "text_prompt": request.text_prompt,
        "chunk_size": request.chunk_size,
    }

    return TrackResponse(task_id=task_id)


@router.post("/retrack", response_model=TrackResponse)
async def retrack_from_frame(request: RetrackRequest, background_tasks: BackgroundTasks):
    """
    Re-track from a specific frame to the end of the video.
    Discards all tracking data from start_frame onwards.
    """
    session = session_manager.get_session(request.video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(request.video_id)

    # Clear existing tracking data from start_frame
    tracking_data = session_manager.get_tracking_data(request.video_id)
    if tracking_data:
        tracking_data.clear_from_frame(request.start_frame)

    # Generate task ID
    task_id = str(uuid.uuid4())

    # Store task info
    _tracking_tasks[task_id] = {
        "video_id": request.video_id,
        "status": "pending",
        "start_frame": request.start_frame,
        "boxes": [b.model_dump() for b in request.boxes],
        "text_prompt": request.text_prompt,
        "chunk_size": request.chunk_size,
        "is_retrack": True,
    }

    return TrackResponse(task_id=task_id)


@router.get("/track/{task_id}/status")
async def get_tracking_status(task_id: str):
    """Get status of a tracking task."""
    if task_id not in _tracking_tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    return _tracking_tasks[task_id]


@router.delete("/track/{task_id}")
async def cancel_tracking(task_id: str):
    """Cancel a tracking task."""
    if task_id not in _tracking_tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    _tracking_tasks[task_id]["status"] = "cancelled"
    return {"status": "cancelled"}


def get_tracking_task(task_id: str):
    """Get tracking task info (for WebSocket)."""
    return _tracking_tasks.get(task_id)


def update_tracking_task_status(task_id: str, status: str):
    """Update tracking task status."""
    if task_id in _tracking_tasks:
        _tracking_tasks[task_id]["status"] = status
