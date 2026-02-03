"""Services package."""

from .id_resolver import compute_iou, match_detections_across_chunks
from .sam3_tracker import SAM3Tracker
from .chunk_manager import ChunkManager
from .export_service import ExportService
