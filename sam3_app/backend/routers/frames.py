"""
Frame and video retrieval router.
"""

from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response, FileResponse

from utils.video_utils import VideoFrameReader
from utils.cleanup import session_manager

router = APIRouter()


@router.get("/frame/{video_id}/{frame_index}")
async def get_frame(video_id: str, frame_index: int):
    """
    Get a specific frame from a video as JPEG image.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(video_id)

    video_path = session["video_path"]
    metadata = session["metadata"]

    # Validate frame index
    if frame_index < 0 or frame_index >= metadata["frame_count"]:
        raise HTTPException(
            status_code=400,
            detail=f"Frame index out of range. Valid range: 0-{metadata['frame_count']-1}"
        )

    # Get frame
    frame_reader = VideoFrameReader(video_path)
    jpeg_data = frame_reader.get_frame_jpeg(frame_index)

    if jpeg_data is None:
        raise HTTPException(status_code=500, detail="Failed to read frame")

    return Response(
        content=jpeg_data,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "public, max-age=3600",
            "X-Frame-Index": str(frame_index),
            "X-Total-Frames": str(metadata["frame_count"]),
        }
    )


@router.get("/video/{video_id}")
async def get_video(video_id: str):
    """
    Stream the video file for browser playback.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(video_id)

    video_path = Path(session["video_path"])
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video file not found")

    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=session["metadata"].get("file_name", "video.mp4"),
    )


@router.get("/metadata/{video_id}")
async def get_metadata(video_id: str):
    """
    Get metadata for a video session.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(video_id)
    return session["metadata"]
