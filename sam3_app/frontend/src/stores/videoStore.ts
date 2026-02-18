/**
 * Video metadata and playback state store.
 */

import { create } from 'zustand';
import type { VideoMetadata } from '@/types';

interface VideoState {
  // Video metadata
  metadata: VideoMetadata | null;
  videoUrl: string | null;

  // Playback state
  isPlaying: boolean;
  currentTime: number;
  currentFrame: number;

  // Marker state
  startFrame: number;
  endFrame: number;

  // Actions
  setMetadata: (metadata: VideoMetadata) => void;
  setVideoUrl: (url: string) => void;
  setIsPlaying: (isPlaying: boolean) => void;
  setCurrentTime: (time: number) => void;
  setCurrentFrame: (frame: number) => void;
  updateTimeAndFrame: (time: number, fps: number) => void;
  setStartFrame: (frame: number) => void;
  setEndFrame: (frame: number) => void;
  resetMarkers: () => void;
  reset: () => void;
}

export const useVideoStore = create<VideoState>((set, get) => ({
  // Initial state
  metadata: null,
  videoUrl: null,
  isPlaying: false,
  currentTime: 0,
  currentFrame: 0,
  startFrame: 0,
  endFrame: 0,

  // Actions
  setMetadata: (metadata) => set({
    metadata,
    startFrame: 0,
    endFrame: metadata.frameCount - 1,
  }),

  setVideoUrl: (url) => set({ videoUrl: url }),

  setIsPlaying: (isPlaying) => set({ isPlaying }),

  setCurrentTime: (time) => set({ currentTime: time }),

  setCurrentFrame: (frame) => set({ currentFrame: frame }),

  updateTimeAndFrame: (time, fps) => {
    const frame = Math.floor(time * fps);
    set({ currentTime: time, currentFrame: frame });
  },

  setStartFrame: (frame) => {
    const { endFrame } = get();
    set({ startFrame: Math.max(0, Math.min(frame, endFrame - 1)) });
  },

  setEndFrame: (frame) => {
    const { startFrame, metadata } = get();
    const maxFrame = metadata ? metadata.frameCount - 1 : frame;
    set({ endFrame: Math.max(startFrame + 1, Math.min(frame, maxFrame)) });
  },

  resetMarkers: () => {
    const { metadata } = get();
    set({
      startFrame: 0,
      endFrame: metadata ? metadata.frameCount - 1 : 0,
    });
  },

  reset: () => set({
    metadata: null,
    videoUrl: null,
    isPlaying: false,
    currentTime: 0,
    currentFrame: 0,
    startFrame: 0,
    endFrame: 0,
  }),
}));
