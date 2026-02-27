"""
Tracking API router.
"""

import logging
import traceback
import uuid
import shutil
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
from fastapi import APIRouter, HTTPException, Query

import torch

from config import get_session_dir
from models.schemas import (
    DetectRequest, DetectResponse,
    TrackRequest, TrackResponse,
    BoundingBoxWithConfidence,
)
from utils.video_utils import VideoFrameReader, extract_chunk_frames
from utils.cleanup import session_manager
from services.sam3_tracker import sam3_tracker

logger = logging.getLogger(__name__)

router = APIRouter()

# Store active tracking tasks
_tracking_tasks = {}

# Single-worker executor (one GPU tracking at a time)
_executor = ThreadPoolExecutor(max_workers=1)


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
        if temp_dir.exists():
            shutil.rmtree(temp_dir)

        return DetectResponse(boxes=boxes)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Detection failed: {str(e)}")


@router.post("/track", response_model=TrackResponse)
async def start_tracking(request: TrackRequest):
    """
    Start tracking objects through the video.
    Returns a task_id to poll for progress and results.
    """
    session = session_manager.get_session(request.video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(request.video_id)

    # Resolve end_frame
    frame_count = session["metadata"]["frame_count"]
    end_frame = request.end_frame if request.end_frame is not None else frame_count - 1
    end_frame = min(end_frame, frame_count - 1)

    if request.start_frame < 0 or request.start_frame >= end_frame:
        raise HTTPException(status_code=400, detail="Invalid start_frame / end_frame range")

    # Generate task ID
    task_id = str(uuid.uuid4())

    # Store task info
    _tracking_tasks[task_id] = {
        "video_id": request.video_id,
        "status": "running",
        "progress_percent": 0,
        "current_frame": 0,
        "total_frames": end_frame - request.start_frame + 1,
        "message": "Starting tracking...",
    }

    # Run tracking in background thread (GPU-bound work)
    _executor.submit(
        _run_tracking_task,
        task_id,
        request.video_id,
        request.start_frame,
        end_frame,
        [b.model_dump() for b in request.boxes],
        request.text_prompt,
        request.chunk_size,
        session,
    )

    return TrackResponse(task_id=task_id)


def _run_tracking_task(
    task_id: str,
    video_id: str,
    start_frame: int,
    end_frame: int,
    boxes: list,
    text_prompt: str | None,
    chunk_size: int,
    session: dict,
):
    """Run tracking in a background thread."""
    try:
        video_path = session["video_path"]
        session_dir = get_session_dir(video_id)
        frame_reader = VideoFrameReader(video_path)

        def progress_callback(current_frame: int, total_frames: int):
            # Check for cancellation
            if _tracking_tasks.get(task_id, {}).get("status") == "cancelled":
                raise InterruptedError("Tracking cancelled")

            percent = int((current_frame / max(total_frames, 1)) * 100)
            _tracking_tasks[task_id].update({
                "progress_percent": percent,
                "current_frame": current_frame,
                "total_frames": total_frames,
                "message": f"Processing frame {current_frame}/{total_frames}",
            })

        # SAM3's tracker enters a permanent bfloat16 autocast in the thread
        # that loads the model.  torch.autocast is thread-local, so we must
        # re-enter it here since tracking runs in a background thread.
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
            tracking_data = sam3_tracker.track_video_chunked(
                video_path=video_path,
                frame_reader=frame_reader,
                start_frame=start_frame,
                end_frame=end_frame,
                boxes=boxes,
                text_prompt=text_prompt,
                chunk_size=chunk_size,
                session_dir=session_dir,
                progress_callback=progress_callback,
            )

        # Merge results into existing session data
        session_manager.merge_tracking_data(video_id, tracking_data, start_frame, end_frame)

        _tracking_tasks[task_id].update({
            "status": "completed",
            "progress_percent": 100,
            "message": "Tracking complete",
            "total_detections": tracking_data.total_detections,
            "unique_tracks": tracking_data.unique_tracks,
        })

    except InterruptedError:
        _tracking_tasks[task_id]["status"] = "cancelled"
    except Exception as e:
        logger.error("[tracking] Task %s FAILED:\n%s", task_id, traceback.format_exc())
        _tracking_tasks[task_id].update({
            "status": "error",
            "message": str(e),
        })


@router.get("/track/{task_id}/status")
async def get_tracking_status(task_id: str):
    """Get status and progress of a tracking task."""
    if task_id not in _tracking_tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    task = _tracking_tasks[task_id]
    return {
        "status": task["status"],
        "progress_percent": task.get("progress_percent", 0),
        "current_frame": task.get("current_frame", 0),
        "total_frames": task.get("total_frames", 0),
        "message": task.get("message", ""),
    }


@router.get("/track/{task_id}/results")
async def get_tracking_results(task_id: str):
    """Get full tracking results when task is completed."""
    if task_id not in _tracking_tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    task = _tracking_tasks[task_id]
    if task["status"] != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Task not completed (status: {task['status']})"
        )

    video_id = task["video_id"]
    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        raise HTTPException(status_code=404, detail="No tracking data found")

    return {"frames": tracking_data.to_dict()}


@router.delete("/track/{task_id}")
async def cancel_tracking(task_id: str):
    """Cancel a tracking task."""
    if task_id not in _tracking_tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    _tracking_tasks[task_id]["status"] = "cancelled"
    return {"status": "cancelled"}


@router.get("/tracking/{video_id}/data")
async def get_tracking_data(video_id: str):
    """Get all tracking data for a video."""
    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        raise HTTPException(status_code=404, detail="No tracking data found")

    return {"frames": tracking_data.to_dict()}


@router.get("/tracks/{video_id}")
async def get_tracks(video_id: str):
    """Get track info for a video."""
    from config import get_track_color

    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        return {"tracks": []}

    track_ids = tracking_data.get_all_track_ids()
    tracks = []
    for tid in track_ids:
        color = get_track_color(tid)
        info = tracking_data.get_track_info(tid, color)
        tracks.append(info.to_dict() if hasattr(info, 'to_dict') else {
            "track_id": info.track_id,
            "color": info.color,
            "label": info.label,
            "frame_ranges": info.frame_ranges,
            "total_detections": info.total_detections,
        })

    return {"tracks": tracks}


@router.post("/tracks/{video_id}/merge")
async def merge_tracks(
    video_id: str,
    source_track_id: int,
    target_track_id: int,
    start_frame: Optional[int] = Query(None),
    end_frame: Optional[int] = Query(None),
):
    """Merge two tracks, optionally only within a frame range."""
    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        raise HTTPException(status_code=404, detail="No tracking data found")

    if start_frame is not None and end_frame is not None:
        tracking_data.merge_tracks_in_range(source_track_id, target_track_id, start_frame, end_frame)
    else:
        tracking_data.merge_tracks(source_track_id, target_track_id)

    return {
        "status": "ok",
        "remaining_tracks": tracking_data.get_all_track_ids(),
    }
