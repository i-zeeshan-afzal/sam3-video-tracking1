"""
Export API router.
"""

import uuid
import asyncio
from pathlib import Path
from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse

from config import get_session_dir
from models.schemas import ExportVideoRequest, ExportResponse
from utils.cleanup import session_manager
from services.export_service import export_service

router = APIRouter()

# Store active export tasks
_export_tasks = {}


@router.get("/export/csv/{video_id}")
async def export_csv(video_id: str):
    """
    Export tracking data as CSV file.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        raise HTTPException(status_code=400, detail="No tracking data available")

    session_manager.update_activity(video_id)
    metadata = session["metadata"]

    # Generate CSV
    session_dir = get_session_dir(video_id)
    export_dir = session_dir / "export"
    export_dir.mkdir(exist_ok=True)
    csv_path = export_dir / "detections.csv"

    export_service.export_csv(
        tracking_data=tracking_data,
        output_path=str(csv_path),
        video_width=metadata["width"],
        video_height=metadata["height"],
    )

    return FileResponse(
        path=csv_path,
        media_type="text/csv",
        filename=f"{video_id}_detections.csv",
    )


@router.post("/export/video/{video_id}", response_model=ExportResponse)
async def start_video_export(video_id: str, request: ExportVideoRequest):
    """
    Start exporting annotated video.
    Progress is streamed via WebSocket.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        raise HTTPException(status_code=400, detail="No tracking data available")

    session_manager.update_activity(video_id)

    # Generate task ID
    task_id = str(uuid.uuid4())

    # Store task info
    _export_tasks[task_id] = {
        "video_id": video_id,
        "status": "pending",
        "include_masks": request.include_masks,
        "progress": 0,
    }

    # Start export in background
    asyncio.create_task(run_video_export(video_id, task_id))

    return ExportResponse(task_id=task_id)


async def run_video_export(video_id: str, task_id: str):
    """Run video export in background."""
    session = session_manager.get_session(video_id)
    if not session:
        _export_tasks[task_id]["status"] = "error"
        return

    _export_tasks[task_id]["status"] = "running"

    try:
        video_path = session["video_path"]
        tracking_data = session_manager.get_tracking_data(video_id)

        session_dir = get_session_dir(video_id)
        export_dir = session_dir / "export"
        export_dir.mkdir(exist_ok=True)
        output_path = export_dir / "output.mp4"

        # Progress callback
        def progress_callback(percent: int, message: str):
            _export_tasks[task_id]["progress"] = percent
            _export_tasks[task_id]["message"] = message

            # Send WebSocket message if connected
            websocket = session_manager.get_websocket(video_id)
            if websocket:
                asyncio.create_task(websocket.send_json({
                    "type": "export_progress",
                    "percent": percent,
                    "message": message,
                }))

        # Run export
        await export_service.export_annotated_video(
            video_path=video_path,
            tracking_data=tracking_data,
            output_path=str(output_path),
            progress_callback=progress_callback,
            include_masks=_export_tasks[task_id].get("include_masks", False),
        )

        _export_tasks[task_id]["status"] = "completed"
        _export_tasks[task_id]["output_path"] = str(output_path)

        # Send completion message
        websocket = session_manager.get_websocket(video_id)
        if websocket:
            await websocket.send_json({
                "type": "export_complete",
                "export_type": "video",
                "download_url": f"/api/export/video/{video_id}/download",
            })

    except Exception as e:
        _export_tasks[task_id]["status"] = "error"
        _export_tasks[task_id]["error"] = str(e)


@router.get("/export/video/{video_id}/download")
async def download_video(video_id: str):
    """
    Download the exported annotated video.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_dir = get_session_dir(video_id)
    video_path = session_dir / "export" / "output.mp4"

    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Exported video not found")

    return FileResponse(
        path=video_path,
        media_type="video/mp4",
        filename=f"{video_id}_annotated.mp4",
    )


@router.get("/export/video/{task_id}/status")
async def get_export_status(task_id: str):
    """Get status of a video export task."""
    if task_id not in _export_tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    return _export_tasks[task_id]


# Track merge endpoint
@router.post("/tracks/{video_id}/merge")
async def merge_tracks(video_id: str, source_track_id: int, target_track_id: int):
    """
    Merge one track into another.
    All detections from source_track_id are reassigned to target_track_id.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        raise HTTPException(status_code=400, detail="No tracking data available")

    session_manager.update_activity(video_id)

    # Perform merge
    tracking_data.merge_tracks(source_track_id, target_track_id)

    return {
        "status": "ok",
        "message": f"Track {source_track_id} merged into track {target_track_id}",
        "remaining_tracks": tracking_data.get_all_track_ids(),
    }


@router.get("/tracks/{video_id}")
async def get_tracks(video_id: str):
    """
    Get all track information for a video.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        return {"tracks": []}

    session_manager.update_activity(video_id)

    from config import get_track_color

    tracks = []
    for track_id in tracking_data.get_all_track_ids():
        track_info = tracking_data.get_track_info(track_id, get_track_color(track_id))
        tracks.append(track_info.to_dict())

    return {"tracks": tracks}


@router.get("/tracking/{video_id}/data")
async def get_tracking_data(video_id: str):
    """
    Get all tracking data for a video.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    tracking_data = session_manager.get_tracking_data(video_id)
    if not tracking_data:
        return {"frames": {}}

    session_manager.update_activity(video_id)

    return {"frames": tracking_data.to_dict()}
