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

  // Actions
  setMetadata: (metadata: VideoMetadata) => void;
  setVideoUrl: (url: string) => void;
  setIsPlaying: (isPlaying: boolean) => void;
  setCurrentTime: (time: number) => void;
  setCurrentFrame: (frame: number) => void;
  updateTimeAndFrame: (time: number, fps: number) => void;
  reset: () => void;
}

export const useVideoStore = create<VideoState>((set, get) => ({
  // Initial state
  metadata: null,
  videoUrl: null,
  isPlaying: false,
  currentTime: 0,
  currentFrame: 0,

  // Actions
  setMetadata: (metadata) => set({ metadata }),

  setVideoUrl: (url) => set({ videoUrl: url }),

  setIsPlaying: (isPlaying) => set({ isPlaying }),

  setCurrentTime: (time) => set({ currentTime: time }),

  setCurrentFrame: (frame) => set({ currentFrame: frame }),

  updateTimeAndFrame: (time, fps) => {
    const frame = Math.floor(time * fps);
    set({ currentTime: time, currentFrame: frame });
  },

  reset: () => set({
    metadata: null,
    videoUrl: null,
    isPlaying: false,
    currentTime: 0,
    currentFrame: 0,
  }),
}));
