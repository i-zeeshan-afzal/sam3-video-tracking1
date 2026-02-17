"""
Segment API router — click-to-segment endpoints.
"""

import logging
import traceback
import shutil
from fastapi import APIRouter, HTTPException

from config import get_session_dir
from models.schemas import SegmentClickRequest, SegmentClickResponse, BoundingBox
from utils.video_utils import extract_chunk_frames
from utils.cleanup import session_manager
from services.sam3_tracker import sam3_tracker

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/segment/click", response_model=SegmentClickResponse)
async def segment_click(request: SegmentClickRequest):
    """
    Segment an object by clicking on it.
    Initializes a SAM3 session on first click, reuses it for subsequent clicks.
    """
    logger.info(
        "[segment_click] Request: video_id=%s, frame_index=%d, x=%.1f, y=%.1f, obj_id=%d",
        request.video_id, request.frame_index, request.x, request.y, request.obj_id,
    )

    session = session_manager.get_session(request.video_id)
    if not session:
        logger.warning("[segment_click] Session not found for video_id=%s", request.video_id)
        raise HTTPException(status_code=404, detail="Session not found")

    session_manager.update_activity(request.video_id)

    metadata = session["metadata"]
    width = metadata["width"]
    height = metadata["height"]
    logger.info("[segment_click] Video dimensions: %dx%d, total_frames=%d", width, height, metadata["frame_count"])

    # Validate frame index
    if request.frame_index < 0 or request.frame_index >= metadata["frame_count"]:
        logger.warning("[segment_click] Frame index %d out of range [0, %d)", request.frame_index, metadata["frame_count"])
        raise HTTPException(status_code=400, detail="Frame index out of range")

    try:
        # Check if we need to (re)initialize the segment session
        current_frame = sam3_tracker.get_segment_frame_index(request.video_id)
        logger.info("[segment_click] Current segment frame: %s, requested: %d", current_frame, request.frame_index)

        if current_frame is None or current_frame != request.frame_index:
            # Extract a small chunk of frames around the target frame.
            session_dir = get_session_dir(request.video_id)
            frame_dir = str(session_dir / "_segment_frames")

            total_frames = metadata["frame_count"]
            chunk_end = min(request.frame_index + 30, total_frames)

            logger.info(
                "[segment_click] Extracting frames [%d, %d) to %s",
                request.frame_index, chunk_end, frame_dir,
            )
            extract_chunk_frames(
                session["video_path"],
                request.frame_index,
                chunk_end,
                frame_dir,
                show_progress=False,
            )

            # Verify frames were extracted
            import os
            if os.path.exists(frame_dir):
                frame_files = os.listdir(frame_dir)
                logger.info("[segment_click] Extracted %d frame files: %s", len(frame_files), frame_files[:5])
            else:
                logger.error("[segment_click] Frame dir does not exist after extraction: %s", frame_dir)

            logger.info("[segment_click] Initializing segment session...")
            sam3_tracker.init_segment_session(
                request.video_id, frame_dir, request.frame_index
            )
            logger.info("[segment_click] Segment session initialized successfully")

        # Convert absolute pixel coords to relative (0-1)
        x_rel = request.x / width
        y_rel = request.y / height
        logger.info("[segment_click] Click coords: abs=(%.1f, %.1f) -> rel=(%.4f, %.4f)", request.x, request.y, x_rel, y_rel)

        # Perform segmentation click
        logger.info("[segment_click] Calling sam3_tracker.segment_click(obj_id=%d)...", request.obj_id)
        result = sam3_tracker.segment_click(
            request.video_id, x_rel, y_rel, request.obj_id
        )
        logger.info("[segment_click] segment_click result: %s", result)

        # Convert relative box to absolute pixels
        box_xywh = result["box_xywh"]
        box = BoundingBox(
            track_id=result["obj_id"],
            x=float(box_xywh[0]) * width,
            y=float(box_xywh[1]) * height,
            width=float(box_xywh[2]) * width,
            height=float(box_xywh[3]) * height,
        )
        logger.info("[segment_click] Response box: x=%.1f, y=%.1f, w=%.1f, h=%.1f, confidence=%.3f",
                     box.x, box.y, box.width, box.height, result["prob"])

        return SegmentClickResponse(
            obj_id=result["obj_id"],
            box=box,
            confidence=result["prob"],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("[segment_click] FAILED with exception:\n%s", traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Segmentation failed: {str(e)}")


@router.delete("/segment/{video_id}/{obj_id}")
async def segment_remove_object(video_id: str, obj_id: int):
    """Remove an object from the segment session."""
    if not sam3_tracker.has_segment_session(video_id):
        raise HTTPException(status_code=404, detail="No segment session found")

    try:
        sam3_tracker.segment_remove_object(video_id, obj_id)
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/segment/{video_id}")
async def close_segment_session(video_id: str):
    """Close the segment session for a video."""
    sam3_tracker.close_segment_session(video_id)
    return {"status": "ok"}
