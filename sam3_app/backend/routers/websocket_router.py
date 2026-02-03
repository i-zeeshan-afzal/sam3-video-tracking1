"""
WebSocket router for real-time tracking progress.
"""

import asyncio
import json
from pathlib import Path
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import get_session_dir
from utils.video_utils import VideoFrameReader
from utils.cleanup import session_manager
from services.sam3_tracker import sam3_tracker
from routers.tracking import get_tracking_task, update_tracking_task_status

router = APIRouter()


class ConnectionManager:
    """Manages WebSocket connections."""

    def __init__(self):
        self.active_connections: dict = {}  # video_id -> WebSocket

    async def connect(self, websocket: WebSocket, video_id: str):
        await websocket.accept()
        self.active_connections[video_id] = websocket
        session_manager.set_websocket(video_id, websocket)

    def disconnect(self, video_id: str):
        if video_id in self.active_connections:
            del self.active_connections[video_id]
        session_manager.set_websocket(video_id, None)

    async def send_message(self, video_id: str, message: dict):
        if video_id in self.active_connections:
            await self.active_connections[video_id].send_json(message)

    def get_websocket(self, video_id: str) -> WebSocket:
        return self.active_connections.get(video_id)


manager = ConnectionManager()


@router.websocket("/ws/{video_id}")
async def websocket_endpoint(websocket: WebSocket, video_id: str):
    """
    WebSocket endpoint for real-time tracking progress.

    Client can send:
    - {"type": "start_tracking", "task_id": "..."}
    - {"type": "ping"}

    Server sends:
    - {"type": "tracking_frame", ...}
    - {"type": "chunk_complete", ...}
    - {"type": "tracking_complete", ...}
    - {"type": "error", "message": "..."}
    - {"type": "pong"}
    """
    # Verify session exists
    session = session_manager.get_session(video_id)
    if not session:
        await websocket.close(code=4004, reason="Session not found")
        return

    await manager.connect(websocket, video_id)

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            message = json.loads(data)

            if message.get("type") == "ping":
                await websocket.send_json({"type": "pong"})

            elif message.get("type") == "start_tracking":
                task_id = message.get("task_id")
                if not task_id:
                    await websocket.send_json({
                        "type": "error",
                        "message": "task_id required"
                    })
                    continue

                # Run tracking in background
                asyncio.create_task(
                    run_tracking(video_id, task_id, websocket)
                )

            elif message.get("type") == "cancel_tracking":
                task_id = message.get("task_id")
                if task_id:
                    update_tracking_task_status(task_id, "cancelled")
                    await websocket.send_json({
                        "type": "tracking_cancelled",
                        "task_id": task_id
                    })

    except WebSocketDisconnect:
        manager.disconnect(video_id)
    except Exception as e:
        print(f"WebSocket error: {e}")
        manager.disconnect(video_id)


async def run_tracking(video_id: str, task_id: str, websocket: WebSocket):
    """Run tracking and stream results via WebSocket."""
    task = get_tracking_task(task_id)
    if not task:
        await websocket.send_json({
            "type": "error",
            "message": "Task not found"
        })
        return

    session = session_manager.get_session(video_id)
    if not session:
        await websocket.send_json({
            "type": "error",
            "message": "Session not found"
        })
        return

    update_tracking_task_status(task_id, "running")
    session_manager.update_activity(video_id)

    try:
        video_path = session["video_path"]
        metadata = session["metadata"]
        session_dir = get_session_dir(video_id)

        frame_reader = VideoFrameReader(video_path)

        # Run chunked tracking
        async for message in sam3_tracker.track_video_chunked(
            video_path=video_path,
            frame_reader=frame_reader,
            start_frame=task["start_frame"],
            boxes=task["boxes"],
            text_prompt=task["text_prompt"],
            chunk_size=task["chunk_size"],
            session_dir=session_dir,
        ):
            # Check if cancelled
            current_task = get_tracking_task(task_id)
            if current_task and current_task.get("status") == "cancelled":
                await websocket.send_json({
                    "type": "tracking_cancelled",
                    "task_id": task_id
                })
                return

            # Handle tracking complete - store data
            if message.get("type") == "tracking_complete":
                tracking_data = message.pop("tracking_data", None)
                if tracking_data:
                    session_manager.set_tracking_data(video_id, tracking_data)

            # Send message to client
            await websocket.send_json(message)

            # Small delay to prevent flooding
            await asyncio.sleep(0.01)

        update_tracking_task_status(task_id, "completed")

    except Exception as e:
        update_tracking_task_status(task_id, "error")
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })
