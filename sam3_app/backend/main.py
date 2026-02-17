"""
FastAPI application entry point for SAM3 Video Tracker.
"""

import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Configure logging so all our logger.info/error calls show up
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

from config import ensure_temp_dir, TEMP_DIR
from routers import upload, frames, tracking, export, segment
from utils.cleanup import session_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    print("Starting SAM3 Video Tracker backend...")
    ensure_temp_dir()
    print(f"Temp directory: {TEMP_DIR}")

    # Start cleanup task
    session_manager.start_cleanup_task()

    yield

    # Shutdown
    print("Shutting down SAM3 Video Tracker backend...")
    session_manager.stop_cleanup_task()
    session_manager.cleanup_all()


app = FastAPI(
    title="SAM3 Video Tracker API",
    description="Video object tracking powered by SAM3",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware for frontend access
# Allows connections from Windows frontend to WSL backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://host.docker.internal:3000",  # Docker Desktop
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Include routers
app.include_router(upload.router, prefix="/api", tags=["upload"])
app.include_router(frames.router, prefix="/api", tags=["frames"])
app.include_router(tracking.router, prefix="/api", tags=["tracking"])
app.include_router(export.router, prefix="/api", tags=["export"])
app.include_router(segment.router, prefix="/api", tags=["segment"])


@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "ok", "service": "SAM3 Video Tracker"}


@app.get("/health")
async def health():
    """Health check endpoint."""
    import torch
    return {
        "status": "ok",
        "cuda_available": torch.cuda.is_available(),
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
