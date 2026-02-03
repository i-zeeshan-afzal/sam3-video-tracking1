"""
Session and cleanup management.
"""

import os
import shutil
import asyncio
import time
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime, timedelta

from config import TEMP_DIR, SESSION_TIMEOUT_MINUTES


class SessionManager:
    """Manages video sessions and cleanup."""

    def __init__(self):
        self._sessions: Dict[str, dict] = {}  # video_id -> session info
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running = False

    def register_session(self, video_id: str, video_path: str, metadata: dict):
        """Register a new session."""
        self._sessions[video_id] = {
            "video_path": video_path,
            "metadata": metadata,
            "last_activity": datetime.now(),
            "tracking_data": None,
            "websocket": None,
        }

    def update_activity(self, video_id: str):
        """Update last activity time for a session."""
        if video_id in self._sessions:
            self._sessions[video_id]["last_activity"] = datetime.now()

    def get_session(self, video_id: str) -> Optional[dict]:
        """Get session info."""
        return self._sessions.get(video_id)

    def session_exists(self, video_id: str) -> bool:
        """Check if session exists."""
        return video_id in self._sessions

    def set_tracking_data(self, video_id: str, tracking_data):
        """Set tracking data for a session."""
        if video_id in self._sessions:
            self._sessions[video_id]["tracking_data"] = tracking_data

    def get_tracking_data(self, video_id: str):
        """Get tracking data for a session."""
        if video_id in self._sessions:
            return self._sessions[video_id].get("tracking_data")
        return None

    def set_websocket(self, video_id: str, websocket):
        """Set WebSocket for a session."""
        if video_id in self._sessions:
            self._sessions[video_id]["websocket"] = websocket

    def get_websocket(self, video_id: str):
        """Get WebSocket for a session."""
        if video_id in self._sessions:
            return self._sessions[video_id].get("websocket")
        return None

    def cleanup_session(self, video_id: str):
        """Clean up a specific session."""
        if video_id in self._sessions:
            session_dir = TEMP_DIR / video_id
            if session_dir.exists():
                shutil.rmtree(session_dir)
            del self._sessions[video_id]
            print(f"Cleaned up session: {video_id}")

    def cleanup_stale_sessions(self):
        """Clean up sessions that have been inactive."""
        timeout = timedelta(minutes=SESSION_TIMEOUT_MINUTES)
        now = datetime.now()
        stale_sessions = []

        for video_id, session in self._sessions.items():
            if now - session["last_activity"] > timeout:
                stale_sessions.append(video_id)

        for video_id in stale_sessions:
            self.cleanup_session(video_id)

        if stale_sessions:
            print(f"Cleaned up {len(stale_sessions)} stale sessions")

    def cleanup_all(self):
        """Clean up all sessions."""
        for video_id in list(self._sessions.keys()):
            self.cleanup_session(video_id)

        # Also clean up any orphaned directories
        if TEMP_DIR.exists():
            for item in TEMP_DIR.iterdir():
                if item.is_dir():
                    shutil.rmtree(item)

    def start_cleanup_task(self):
        """Start background cleanup task."""
        self._running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    def stop_cleanup_task(self):
        """Stop background cleanup task."""
        self._running = False
        if self._cleanup_task:
            self._cleanup_task.cancel()

    async def _cleanup_loop(self):
        """Background cleanup loop."""
        while self._running:
            await asyncio.sleep(60)  # Check every minute
            self.cleanup_stale_sessions()

    def get_session_dir(self, video_id: str) -> Path:
        """Get the directory for a session."""
        session_dir = TEMP_DIR / video_id
        session_dir.mkdir(parents=True, exist_ok=True)
        return session_dir


# Global session manager instance
session_manager = SessionManager()
