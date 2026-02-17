"""
Video upload router.
"""

import os
import uuid
import shutil
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException

from config import MAX_VIDEO_SIZE_MB, get_session_dir
from models.schemas import VideoMetadata
from utils.video_utils import VideoFrameReader
from utils.cleanup import session_manager

router = APIRouter()


@router.post("/upload", response_model=VideoMetadata)
async def upload_video(video: UploadFile = File(...)):
    """
    Upload a video file for processing.

    Returns video metadata including frame count, resolution, and FPS.
    """
    # Validate file type
    if not video.filename.lower().endswith(('.mp4', '.avi', '.mov', '.mkv')):
        raise HTTPException(
            status_code=400,
            detail="Invalid file type. Supported formats: MP4, AVI, MOV, MKV"
        )

    # Generate unique video ID
    video_id = str(uuid.uuid4())
    session_dir = get_session_dir(video_id)

    # Save uploaded file
    video_path = session_dir / "original.mp4"
    print(f'VIDEO PATH: {video_path}')
    try:
        # Check file size (read in chunks to handle large files)
        total_size = 0
        max_size = MAX_VIDEO_SIZE_MB * 1024 * 1024  # Convert to bytes

        with open(video_path, "wb") as f:
            while chunk := await video.read(1024 * 1024):  # 1MB chunks
                total_size += len(chunk)
                if total_size > max_size:
                    # Clean up and raise error
                    f.close()
                    shutil.rmtree(session_dir)
                    raise HTTPException(
                        status_code=413,
                        detail=f"File too large. Maximum size is {MAX_VIDEO_SIZE_MB} MB"
                    )
                f.write(chunk)

        # Extract metadata using VideoFrameReader
        frame_reader = VideoFrameReader(str(video_path))

        if frame_reader.frame_count == 0:
            shutil.rmtree(session_dir)
            raise HTTPException(
                status_code=422,
                detail="Could not read video file. The file may be corrupted or in an unsupported format."
            )

        metadata = VideoMetadata(
            video_id=video_id,
            file_name=video.filename,
            frame_count=frame_reader.frame_count,
            width=frame_reader.width,
            height=frame_reader.height,
            fps=frame_reader.fps,
            duration_seconds=frame_reader.duration_seconds,
        )

        # Register session
        session_manager.register_session(
            video_id=video_id,
            video_path=str(video_path),
            metadata=metadata.model_dump(),
        )

        return metadata

    except HTTPException:
        raise
    except Exception as e:
        # Clean up on error
        if session_dir.exists():
            shutil.rmtree(session_dir)
        raise HTTPException(status_code=500, detail=f"Failed to process video: {str(e)}")


@router.delete("/session/{video_id}")
async def delete_session(video_id: str):
    """
    Delete a session and clean up all associated data.
    """
    if not session_manager.session_exists(video_id):
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.cleanup_session(video_id)
    return {"status": "ok", "message": f"Session {video_id} deleted"}
