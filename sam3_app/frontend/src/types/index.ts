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

// UI State
export type AppMode = 'idle' | 'uploading' | 'editing' | 'tracking' | 'playing' | 'exporting';

export interface ProgressInfo {
  percent: number;
  message: string;
  currentFrame?: number;
  totalFrames?: number;
}
