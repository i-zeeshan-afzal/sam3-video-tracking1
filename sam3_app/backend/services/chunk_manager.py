"""
Chunk management for video processing.
"""

import os
import shutil
from pathlib import Path
from typing import List, Tuple, Optional
from math import ceil

from config import SAM3_CHUNK_SIZE


class ChunkManager:
    """
    Manages chunked processing of videos.
    """

    def __init__(
        self,
        total_frames: int,
        start_frame: int = 0,
        chunk_size: int = SAM3_CHUNK_SIZE,
    ):
        self.total_frames = total_frames
        self.start_frame = start_frame
        self.chunk_size = chunk_size

        self._calculate_chunks()

    def _calculate_chunks(self):
        """Calculate chunk boundaries."""
        remaining = self.total_frames - self.start_frame
        self.num_chunks = ceil(remaining / self.chunk_size)
        self.chunks = []

        for i in range(self.num_chunks):
            chunk_start = self.start_frame + (i * self.chunk_size)
            chunk_end = min(chunk_start + self.chunk_size, self.total_frames)
            self.chunks.append((chunk_start, chunk_end))

    def get_chunk(self, chunk_index: int) -> Tuple[int, int]:
        """Get start and end frame for a chunk."""
        if 0 <= chunk_index < len(self.chunks):
            return self.chunks[chunk_index]
        raise IndexError(f"Chunk index {chunk_index} out of range")

    def get_chunk_for_frame(self, frame_index: int) -> int:
        """Get which chunk a frame belongs to."""
        if frame_index < self.start_frame:
            return -1
        relative_frame = frame_index - self.start_frame
        return relative_frame // self.chunk_size

    def reduce_chunk_size(self):
        """
        Reduce chunk size by half (for OOM recovery).
        Returns new chunk size.
        """
        self.chunk_size = max(100, self.chunk_size // 2)
        self._calculate_chunks()
        return self.chunk_size

    def __len__(self) -> int:
        return self.num_chunks

    def __iter__(self):
        return iter(self.chunks)


class TempFrameManager:
    """
    Manages temporary frame directories for chunked processing.
    """

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir)
        self.temp_dir = self.base_dir / "_temp_chunk_frames"

    def prepare(self):
        """Prepare temp directory."""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    def cleanup(self):
        """Clean up temp directory."""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

    def get_frame_path(self, relative_index: int) -> Path:
        """Get path for a frame by relative index."""
        return self.temp_dir / f"{relative_index:06d}.jpg"

    @property
    def path(self) -> str:
        """Get temp directory path as string."""
        return str(self.temp_dir)
