"""
Frame and video retrieval router.
"""

import os
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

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
async def get_video(video_id: str, request: Request):
    """
    Stream the video file for browser playback with range request support.
    """
    session = session_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(video_id)

    video_path = Path(session["video_path"])
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video file not found")

    file_size = os.path.getsize(video_path)
    range_header = request.headers.get("range")

    if range_header:
        # Parse range header: "bytes=start-end"
        range_spec = range_header.replace("bytes=", "")
        parts = range_spec.split("-")
        start = int(parts[0]) if parts[0] else 0
        end = int(parts[1]) if parts[1] else file_size - 1
        end = min(end, file_size - 1)
        content_length = end - start + 1

        def iter_file():
            with open(video_path, "rb") as f:
                f.seek(start)
                remaining = content_length
                while remaining > 0:
                    chunk_size = min(1024 * 1024, remaining)
                    data = f.read(chunk_size)
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        return StreamingResponse(
            iter_file(),
            status_code=206,
            media_type="video/mp4",
            headers={
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(content_length),
            },
        )
    else:
        # No range header — return full file
        def iter_full_file():
            with open(video_path, "rb") as f:
                while chunk := f.read(1024 * 1024):
                    yield chunk

        return StreamingResponse(
            iter_full_file(),
            media_type="video/mp4",
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(file_size),
            },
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
