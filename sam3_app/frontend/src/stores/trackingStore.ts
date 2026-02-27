/**
 * Tracking data and track info store.
 */

import { create } from 'zustand';
import type { Detection, TrackInfo, BoundingBox } from '@/types';
import { getTrackColor } from '@/lib/colors';
import { generateId } from '@/lib/utils';

interface TrackingState {
  // Tracking data (frame index -> detections)
  frameData: Map<number, Detection[]>;

  // Track info for timeline
  tracks: TrackInfo[];

  // User-drawn boxes for current editing frame
  editingBoxes: BoundingBox[];
  editingFrameIndex: number;

  // Text prompt
  textPrompt: string;

  // Next available track ID
  nextTrackId: number;

  // Actions
  setFrameData: (frames: Record<number, Detection[]>) => void;
  mergeFrameData: (frames: Record<number, Detection[]>, startFrame: number, endFrame: number) => void;
  addFrameData: (frameIndex: number, detections: Detection[]) => void;
  getFrameData: (frameIndex: number) => Detection[];
  clearFromFrame: (startFrame: number) => void;

  setTracks: (tracks: TrackInfo[]) => void;
  mergeTracks: (sourceId: number, targetId: number) => void;
  mergeTracksInRange: (sourceId: number, targetId: number, startFrame: number, endFrame: number) => void;
  updateTracksFromFrameData: () => void;

  setEditingBoxes: (boxes: BoundingBox[]) => void;
  addEditingBox: (box: Omit<BoundingBox, 'id' | 'color'>) => void;
  updateEditingBox: (id: string, updates: Partial<BoundingBox>) => void;
  removeEditingBox: (id: string) => void;
  setEditingFrameIndex: (frameIndex: number) => void;
  loadEditingBoxesFromFrame: (frameIndex: number) => void;
  convertEditingBoxesToDetections: () => { trackId: number; x: number; y: number; width: number; height: number }[];

  setTextPrompt: (prompt: string) => void;
  setNextTrackId: (id: number) => void;
  getNextTrackId: () => number;

  reset: () => void;
}

export const useTrackingStore = create<TrackingState>((set, get) => ({
  // Initial state
  frameData: new Map(),
  tracks: [],
  editingBoxes: [],
  editingFrameIndex: 0,
  textPrompt: '',
  nextTrackId: 0,

  // Frame data actions
  setFrameData: (frames) => {
    const newFrameData = new Map<number, Detection[]>();
    let maxTrackId = 0;
    for (const [frameIndex, detections] of Object.entries(frames)) {
      newFrameData.set(parseInt(frameIndex), detections as Detection[]);
      for (const det of detections as Detection[]) {
        if (det.trackId >= maxTrackId) {
          maxTrackId = det.trackId + 1;
        }
      }
    }
    set({ frameData: newFrameData, nextTrackId: maxTrackId });
  },

  mergeFrameData: (frames, startFrame, endFrame) => {
    const { frameData, nextTrackId } = get();
    const newFrameData = new Map(frameData);

    // Delete existing frames in the range
    for (const frameIndex of newFrameData.keys()) {
      if (frameIndex >= startFrame && frameIndex <= endFrame) {
        newFrameData.delete(frameIndex);
      }
    }

    // Insert new frames
    let maxTrackId = nextTrackId;
    for (const [frameIndex, detections] of Object.entries(frames)) {
      newFrameData.set(parseInt(frameIndex), detections as Detection[]);
      for (const det of detections as Detection[]) {
        if (det.trackId >= maxTrackId) {
          maxTrackId = det.trackId + 1;
        }
      }
    }

    set({ frameData: newFrameData, nextTrackId: maxTrackId });
  },

  addFrameData: (frameIndex, detections) => {
    const { frameData, nextTrackId } = get();
    const newFrameData = new Map(frameData);
    newFrameData.set(frameIndex, detections);

    // Update next track ID if needed
    let maxTrackId = nextTrackId;
    for (const det of detections) {
      if (det.trackId >= maxTrackId) {
        maxTrackId = det.trackId + 1;
      }
    }

    set({ frameData: newFrameData, nextTrackId: maxTrackId });
  },

  getFrameData: (frameIndex) => {
    const { frameData } = get();
    return frameData.get(frameIndex) || [];
  },

  clearFromFrame: (startFrame) => {
    const { frameData } = get();
    const newFrameData = new Map(frameData);
    for (const frameIndex of newFrameData.keys()) {
      if (frameIndex >= startFrame) {
        newFrameData.delete(frameIndex);
      }
    }
    set({ frameData: newFrameData });
  },

  // Track actions
  setTracks: (tracks) => set({ tracks }),

  mergeTracks: (sourceId, targetId) => {
    const { frameData, tracks } = get();
    const newFrameData = new Map<number, Detection[]>();

    // Update all detections
    for (const [frameIndex, detections] of frameData.entries()) {
      const updatedDetections = detections.map((det) =>
        det.trackId === sourceId ? { ...det, trackId: targetId } : det
      );
      newFrameData.set(frameIndex, updatedDetections);
    }

    // Update tracks list
    const newTracks = tracks.filter((t) => t.trackId !== sourceId);

    set({ frameData: newFrameData, tracks: newTracks });
  },

  mergeTracksInRange: (sourceId, targetId, startFrame, endFrame) => {
    const { frameData } = get();
    const newFrameData = new Map<number, Detection[]>();

    for (const [frameIndex, detections] of frameData.entries()) {
      if (frameIndex >= startFrame && frameIndex <= endFrame) {
        const updatedDetections = detections.map((det) =>
          det.trackId === sourceId ? { ...det, trackId: targetId } : det
        );
        newFrameData.set(frameIndex, updatedDetections);
      } else {
        newFrameData.set(frameIndex, detections);
      }
    }

    set({ frameData: newFrameData });
  },

  updateTracksFromFrameData: () => {
    const { frameData } = get();
    const trackMap = new Map<number, { frames: number[]; detections: number }>();

    // Collect track info from all frames
    for (const [frameIndex, detections] of frameData.entries()) {
      for (const det of detections) {
        if (!trackMap.has(det.trackId)) {
          trackMap.set(det.trackId, { frames: [], detections: 0 });
        }
        const info = trackMap.get(det.trackId)!;
        info.frames.push(frameIndex);
        info.detections++;
      }
    }

    // Convert to TrackInfo array
    const tracks: TrackInfo[] = [];
    for (const [trackId, info] of trackMap.entries()) {
      const sortedFrames = info.frames.sort((a, b) => a - b);

      // Build frame ranges
      const frameRanges: [number, number][] = [];
      if (sortedFrames.length > 0) {
        let start = sortedFrames[0];
        let end = sortedFrames[0];
        for (let i = 1; i < sortedFrames.length; i++) {
          if (sortedFrames[i] === end + 1) {
            end = sortedFrames[i];
          } else {
            frameRanges.push([start, end]);
            start = sortedFrames[i];
            end = sortedFrames[i];
          }
        }
        frameRanges.push([start, end]);
      }

      tracks.push({
        trackId,
        color: getTrackColor(trackId),
        label: `Track ${trackId}`,
        frameRanges,
        totalDetections: info.detections,
      });
    }

    set({ tracks: tracks.sort((a, b) => a.trackId - b.trackId) });
  },

  // Editing boxes actions
  setEditingBoxes: (boxes) => set({ editingBoxes: boxes }),

  addEditingBox: (box) => {
    const { editingBoxes, nextTrackId } = get();
    const newBox: BoundingBox = {
      ...box,
      id: generateId(),
      trackId: box.trackId ?? nextTrackId,
      color: getTrackColor(box.trackId ?? nextTrackId),
    };
    set({
      editingBoxes: [...editingBoxes, newBox],
      nextTrackId: Math.max(nextTrackId, newBox.trackId + 1),
    });
  },

  updateEditingBox: (id, updates) => {
    const { editingBoxes } = get();
    const newBoxes = editingBoxes.map((box) =>
      box.id === id ? { ...box, ...updates } : box
    );
    set({ editingBoxes: newBoxes });
  },

  removeEditingBox: (id) => {
    const { editingBoxes } = get();
    set({ editingBoxes: editingBoxes.filter((box) => box.id !== id) });
  },

  setEditingFrameIndex: (frameIndex) => set({ editingFrameIndex: frameIndex }),

  loadEditingBoxesFromFrame: (frameIndex) => {
    const { frameData } = get();
    const detections = frameData.get(frameIndex) || [];

    const boxes: BoundingBox[] = detections.map((det) => ({
      id: generateId(),
      trackId: det.trackId,
      x: det.x,
      y: det.y,
      width: det.width,
      height: det.height,
      frameIndex,
      color: getTrackColor(det.trackId),
      isUserDrawn: false,
    }));

    set({ editingBoxes: boxes, editingFrameIndex: frameIndex });
  },

  convertEditingBoxesToDetections: () => {
    const { editingBoxes } = get();
    return editingBoxes.map((box) => ({
      trackId: box.trackId,
      x: box.x,
      y: box.y,
      width: box.width,
      height: box.height,
    }));
  },

  // Text prompt
  setTextPrompt: (prompt) => set({ textPrompt: prompt }),

  // Track ID
  setNextTrackId: (id) => set({ nextTrackId: id }),

  getNextTrackId: () => {
    const { nextTrackId } = get();
    set({ nextTrackId: nextTrackId + 1 });
    return nextTrackId;
  },

  // Reset
  reset: () => set({
    frameData: new Map(),
    tracks: [],
    editingBoxes: [],
    editingFrameIndex: 0,
    textPrompt: '',
    nextTrackId: 0,
  }),
}));
