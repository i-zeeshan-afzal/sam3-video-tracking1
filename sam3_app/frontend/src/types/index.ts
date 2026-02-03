/**
 * Shared TypeScript types for the SAM3 Video Tracker frontend.
 */

// Video metadata returned from backend
export interface VideoMetadata {
  videoId: string;
  fileName: string;
  frameCount: number;
  width: number;
  height: number;
  fps: number;
  durationSeconds: number;
}

// Detection from tracking
export interface Detection {
  trackId: number;
  x: number;  // top-left x in absolute pixels
  y: number;  // top-left y in absolute pixels
  width: number;  // box width in absolute pixels
  height: number;  // box height in absolute pixels
  confidence: number;  // 0.0 - 1.0
}

// Frame data with all detections
export interface FrameData {
  frameIndex: number;
  detections: Detection[];
}

// Track info for timeline
export interface TrackInfo {
  trackId: number;
  color: string;
  label: string;
  frameRanges: [number, number][];  // [startFrame, endFrame] pairs
  totalDetections: number;
}

// Bounding box for drawing/editing
export interface BoundingBox {
  id: string;  // unique box ID (uuid)
  trackId: number;
  x: number;
  y: number;
  width: number;
  height: number;
  frameIndex: number;
  color: string;
  isUserDrawn: boolean;
}

// WebSocket message types
export type WebSocketMessageType =
  | 'tracking_frame'
  | 'chunk_complete'
  | 'tracking_complete'
  | 'export_progress'
  | 'export_complete'
  | 'error'
  | 'pong';

export interface TrackingFrameMessage {
  type: 'tracking_frame';
  frame_index: number;
  total_frames: number;
  chunk_index: number;
  total_chunks: number;
  detections: Detection[];
}

export interface ChunkCompleteMessage {
  type: 'chunk_complete';
  chunk_index: number;
  total_chunks: number;
  objects_carried: number;
}

export interface TrackingCompleteMessage {
  type: 'tracking_complete';
  total_frames: number;
  total_detections: number;
  unique_tracks: number;
}

export interface ExportProgressMessage {
  type: 'export_progress';
  percent: number;
  message: string;
}

export interface ExportCompleteMessage {
  type: 'export_complete';
  export_type: 'video' | 'csv';
  download_url: string;
}

export interface ErrorMessage {
  type: 'error';
  message: string;
}

export type WebSocketMessage =
  | TrackingFrameMessage
  | ChunkCompleteMessage
  | TrackingCompleteMessage
  | ExportProgressMessage
  | ExportCompleteMessage
  | ErrorMessage
  | { type: 'pong' };

// UI State
export type AppMode = 'idle' | 'uploading' | 'editing' | 'tracking' | 'playing' | 'exporting';

export interface ProgressInfo {
  percent: number;
  message: string;
  currentChunk?: number;
  totalChunks?: number;
  currentFrame?: number;
  totalFrames?: number;
}

// Track merge request
export interface TrackMergeRequest {
  sourceTrackId: number;
  targetTrackId: number;
}
