/**
 * API client functions for the SAM3 Video Tracker backend.
 */

import axios from 'axios';
import type {
  VideoMetadata,
  Detection,
  TrackInfo,
} from '@/types';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: API_URL,
  timeout: 30000,
});

// Upload video
export async function uploadVideo(
  file: File,
  onUploadProgress?: (progressEvent: { loaded: number; total: number; percent: number }) => void,
): Promise<VideoMetadata> {
  const formData = new FormData();
  formData.append('video', file);

  const response = await api.post('/api/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
    timeout: 1800000,  // 30 minute timeout for very large files
    onUploadProgress: (event) => {
      if (onUploadProgress && event.total) {
        onUploadProgress({
          loaded: event.loaded,
          total: event.total,
          percent: Math.round((event.loaded / event.total) * 100),
        });
      }
    },
  });

  const data = response.data;
  return {
    videoId: data.video_id,
    fileName: data.file_name,
    frameCount: data.frame_count,
    width: data.width,
    height: data.height,
    fps: data.fps,
    durationSeconds: data.duration_seconds,
  };
}

// Get frame URL
export function getFrameUrl(videoId: string, frameIndex: number): string {
  return `${API_URL}/api/frame/${videoId}/${frameIndex}`;
}

// Get video stream URL (served from backend)
export function getVideoUrl(videoId: string): string {
  return `${API_URL}/api/video/${videoId}`;
}

// Get video metadata
export async function getMetadata(videoId: string): Promise<VideoMetadata> {
  const response = await api.get(`/api/metadata/${videoId}`);
  const data = response.data;
  return {
    videoId: data.video_id,
    fileName: data.file_name,
    frameCount: data.frame_count,
    width: data.width,
    height: data.height,
    fps: data.fps,
    durationSeconds: data.duration_seconds,
  };
}

// Detect objects using text prompt
export async function detectObjects(
  videoId: string,
  frameIndex: number,
  textPrompt: string,
): Promise<Detection[]> {
  const response = await api.post('/api/detect', {
    video_id: videoId,
    frame_index: frameIndex,
    text_prompt: textPrompt,
  });

  return response.data.boxes.map((box: {
    track_id: number;
    x: number;
    y: number;
    width: number;
    height: number;
    confidence: number;
  }) => ({
    trackId: box.track_id,
    x: box.x,
    y: box.y,
    width: box.width,
    height: box.height,
    confidence: box.confidence,
  }));
}

// Start tracking
export async function startTracking(
  videoId: string,
  startFrame: number,
  boxes: { trackId: number; x: number; y: number; width: number; height: number }[],
  textPrompt?: string,
  chunkSize: number = 500,
  endFrame?: number,
): Promise<string> {
  const response = await api.post('/api/track', {
    video_id: videoId,
    start_frame: startFrame,
    end_frame: endFrame ?? null,
    boxes: boxes.map(b => ({
      track_id: b.trackId,
      x: b.x,
      y: b.y,
      width: b.width,
      height: b.height,
    })),
    text_prompt: textPrompt || null,
    chunk_size: chunkSize,
  });

  return response.data.task_id;
}

// Get tracking task status (for polling)
export async function getTrackingStatus(taskId: string): Promise<{
  status: string;
  progressPercent: number;
  currentFrame: number;
  totalFrames: number;
  message: string;
}> {
  const response = await api.get(`/api/track/${taskId}/status`);
  const data = response.data;
  return {
    status: data.status,
    progressPercent: data.progress_percent,
    currentFrame: data.current_frame,
    totalFrames: data.total_frames,
    message: data.message,
  };
}

// Get tracking results when complete
export async function getTrackingResults(
  taskId: string,
): Promise<Record<number, Detection[]>> {
  const response = await api.get(`/api/track/${taskId}/results`);
  const frames: Record<number, Detection[]> = {};
  for (const [frameIndex, detections] of Object.entries(response.data.frames)) {
    frames[parseInt(frameIndex)] = (detections as Array<{
      track_id: number; x: number; y: number; width: number; height: number; confidence: number;
    }>).map((d) => ({
      trackId: d.track_id,
      x: d.x,
      y: d.y,
      width: d.width,
      height: d.height,
      confidence: d.confidence,
    }));
  }
  return frames;
}

// Segment click (click-to-segment)
export async function segmentClick(
  videoId: string,
  frameIndex: number,
  x: number,
  y: number,
  objId: number,
): Promise<{
  objId: number;
  box: { trackId: number; x: number; y: number; width: number; height: number };
  confidence: number;
}> {
  const response = await api.post('/api/segment/click', {
    video_id: videoId,
    frame_index: frameIndex,
    x,
    y,
    obj_id: objId,
  });

  const data = response.data;
  return {
    objId: data.obj_id,
    box: {
      trackId: data.box.track_id,
      x: data.box.x,
      y: data.box.y,
      width: data.box.width,
      height: data.box.height,
    },
    confidence: data.confidence,
  };
}

// Remove object from segment session
export async function segmentRemoveObject(
  videoId: string,
  objId: number,
): Promise<void> {
  await api.delete(`/api/segment/${videoId}/${objId}`);
}

// Close segment session
export async function closeSegmentSession(videoId: string): Promise<void> {
  await api.delete(`/api/segment/${videoId}`);
}

// Export CSV
export function getExportCsvUrl(
  videoId: string,
  startFrame?: number,
  endFrame?: number,
): string {
  let url = `${API_URL}/api/export/csv/${videoId}`;
  const params = new URLSearchParams();
  if (startFrame !== undefined) params.set('start_frame', String(startFrame));
  if (endFrame !== undefined) params.set('end_frame', String(endFrame));
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

// Start video export
export async function startVideoExport(
  videoId: string,
  includeMasks: boolean = false,
  startFrame?: number,
  endFrame?: number,
): Promise<string> {
  const response = await api.post(`/api/export/video/${videoId}`, {
    include_masks: includeMasks,
    start_frame: startFrame ?? null,
    end_frame: endFrame ?? null,
  });

  return response.data.task_id;
}

// Get export status (for polling)
export async function getExportStatus(taskId: string): Promise<{
  status: string;
  progress: number;
  message: string;
  videoId: string;
}> {
  const response = await api.get(`/api/export/video/${taskId}/status`);
  return response.data;
}

// Get export download URL
export function getExportVideoUrl(videoId: string): string {
  return `${API_URL}/api/export/video/${videoId}/download`;
}

// Get all tracks
export async function getTracks(videoId: string): Promise<TrackInfo[]> {
  const response = await api.get(`/api/tracks/${videoId}`);

  return response.data.tracks.map((t: {
    track_id: number;
    color: string;
    label: string;
    frame_ranges: [number, number][];
    total_detections: number;
  }) => ({
    trackId: t.track_id,
    color: t.color,
    label: t.label,
    frameRanges: t.frame_ranges,
    totalDetections: t.total_detections,
  }));
}

// Merge tracks (optionally within a frame range)
export async function mergeTracks(
  videoId: string,
  sourceTrackId: number,
  targetTrackId: number,
  startFrame?: number,
  endFrame?: number,
): Promise<void> {
  const params: Record<string, number> = {
    source_track_id: sourceTrackId,
    target_track_id: targetTrackId,
  };
  if (startFrame !== undefined) params.start_frame = startFrame;
  if (endFrame !== undefined) params.end_frame = endFrame;

  await api.post(`/api/tracks/${videoId}/merge`, null, { params });
}

// Get tracking data
export async function getTrackingData(
  videoId: string,
): Promise<Record<number, Detection[]>> {
  const response = await api.get(`/api/tracking/${videoId}/data`);

  const frames: Record<number, Detection[]> = {};
  for (const [frameIndex, detections] of Object.entries(response.data.frames)) {
    frames[parseInt(frameIndex)] = (detections as Array<{
      track_id: number;
      x: number;
      y: number;
      width: number;
      height: number;
      confidence: number;
    }>).map((d) => ({
      trackId: d.track_id,
      x: d.x,
      y: d.y,
      width: d.width,
      height: d.height,
      confidence: d.confidence,
    }));
  }

  return frames;
}

// Delete session
export async function deleteSession(videoId: string): Promise<void> {
  await api.delete(`/api/session/${videoId}`);
}

// Health check
export async function healthCheck(): Promise<{
  status: string;
  cudaAvailable: boolean;
  gpuName: string | null;
}> {
  const response = await api.get('/health');
  return {
    status: response.data.status,
    cudaAvailable: response.data.cuda_available,
    gpuName: response.data.gpu_name,
  };
}
