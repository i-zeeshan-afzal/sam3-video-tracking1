"""
Configuration settings for SAM3 Video Tracker backend.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# CORS settings
# Comma-separated list of allowed origins, or "*" to allow all
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")

# Base directories
BASE_DIR = Path(__file__).parent
TEMP_DIR = Path(os.getenv("TEMP_DIR", "/tmp/sam3tracker"))

# SAM3 settings
SAM3_CHUNK_SIZE = int(os.getenv("SAM3_CHUNK_SIZE", "500"))
SAM3_IOU_THRESHOLD = float(os.getenv("SAM3_IOU_THRESHOLD", "0.3"))
SAM3_MASK_ALPHA = float(os.getenv("SAM3_MASK_ALPHA", "0.5"))

# Video settings
OUTPUT_FPS = int(os.getenv("OUTPUT_FPS", "24"))
MAX_VIDEO_SIZE_MB = int(os.getenv("MAX_VIDEO_SIZE_MB", "2000"))

# Session settings
SESSION_TIMEOUT_MINUTES = int(os.getenv("SESSION_TIMEOUT_MINUTES", "30"))

# GPU settings
CUDA_VISIBLE_DEVICES = os.getenv("CUDA_VISIBLE_DEVICES", "0")

# Color palette for track IDs
TRACK_COLORS = [
    "#FF6B6B",  # red
    "#4ECDC4",  # teal
    "#45B7D1",  # blue
    "#96CEB4",  # green
    "#FFEAA7",  # yellow
    "#DDA0DD",  # plum
    "#98D8C8",  # mint
    "#F7DC6F",  # gold
    "#BB8FCE",  # purple
    "#F0B27A",  # orange
]


def get_track_color(track_id: int) -> str:
    """Get color for a track ID (cycles through palette)."""
    return TRACK_COLORS[track_id % len(TRACK_COLORS)]


def ensure_temp_dir() -> Path:
    """Ensure temp directory exists and return path."""
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    return TEMP_DIR


def get_session_dir(video_id: str) -> Path:
    """Get directory for a specific session."""
    session_dir = TEMP_DIR / video_id
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir
