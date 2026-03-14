/**
 * Video element control hook.
 */

import { useRef, useEffect, useCallback, useState } from 'react';
import { useVideoStore } from '@/stores/videoStore';
import { timeToFrame, frameToTime } from '@/lib/utils';

interface UseVideoPlayerOptions {
  onPlay?: () => void;
  onPause?: () => void;
  onTimeUpdate?: (time: number, frame: number) => void;
  onSeeked?: (time: number, frame: number) => void;
}

export function useVideoPlayer(options: UseVideoPlayerOptions = {}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [isReady, setIsReady] = useState(false);

  const {
    metadata,
    isPlaying,
    setIsPlaying,
    updateTimeAndFrame,
    setStartFrame,
    setEndFrame,
  } = useVideoStore();

  const fps = metadata?.fps || 24;

  // Play video
  const play = useCallback(() => {
    if (videoRef.current) {
      videoRef.current.play().catch((err) => {
        console.warn('Video play failed:', err.message);
      });
    }
  }, []);

  // Pause video
  const pause = useCallback(() => {
    if (videoRef.current) {
      videoRef.current.pause();
    }
  }, []);

  // Toggle play/pause
  const togglePlayPause = useCallback(() => {
    if (isPlaying) {
      pause();
    } else {
      play();
    }
  }, [isPlaying, play, pause]);

  // Seek to specific time
  const seekToTime = useCallback((time: number) => {
    if (videoRef.current && metadata) {
      const clampedTime = Math.max(0, Math.min(time, metadata.durationSeconds));
      videoRef.current.currentTime = clampedTime;
    }
  }, [metadata]);

  // Seek to specific frame
  const seekToFrame = useCallback((frameIndex: number) => {
    if (metadata) {
      const time = frameToTime(frameIndex, fps);
      seekToTime(time);
    }
  }, [metadata, fps, seekToTime]);

  // Step forward one frame
  const stepForward = useCallback(() => {
    if (videoRef.current && metadata) {
      const currentFrame = timeToFrame(videoRef.current.currentTime, fps);
      const nextFrame = Math.min(currentFrame + 1, metadata.frameCount - 1);
      seekToFrame(nextFrame);
    }
  }, [metadata, fps, seekToFrame]);

  // Step backward one frame
  const stepBackward = useCallback(() => {
    if (videoRef.current) {
      const currentFrame = timeToFrame(videoRef.current.currentTime, fps);
      const prevFrame = Math.max(currentFrame - 1, 0);
      seekToFrame(prevFrame);
    }
  }, [fps, seekToFrame]);

  // Get current frame index
  const getCurrentFrame = useCallback(() => {
    if (videoRef.current) {
      return timeToFrame(videoRef.current.currentTime, fps);
    }
    return 0;
  }, [fps]);

  // Get current time
  const getCurrentTime = useCallback(() => {
    return videoRef.current?.currentTime || 0;
  }, []);

  // Video event handlers
  const handlePlay = useCallback(() => {
    setIsPlaying(true);
    options.onPlay?.();
  }, [setIsPlaying, options.onPlay]);

  const handlePause = useCallback(() => {
    setIsPlaying(false);
    options.onPause?.();
  }, [setIsPlaying, options.onPause]);

  const handleTimeUpdate = useCallback(() => {
    if (videoRef.current) {
      const time = videoRef.current.currentTime;
      const frame = timeToFrame(time, fps);
      updateTimeAndFrame(time, fps);
      options.onTimeUpdate?.(time, frame);
    }
  }, [fps, updateTimeAndFrame, options.onTimeUpdate]);

  const handleSeeked = useCallback(() => {
    if (videoRef.current) {
      const time = videoRef.current.currentTime;
      const frame = timeToFrame(time, fps);
      updateTimeAndFrame(time, fps);
      options.onSeeked?.(time, frame);
    }
  }, [fps, updateTimeAndFrame, options.onSeeked]);

  const handleLoadedMetadata = useCallback(() => {
    setIsReady(true);
    // Force browser to decode and display the first frame
    if (videoRef.current) {
      videoRef.current.currentTime = 0.001;
    }
  }, []);

  // Keyboard controls
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Ignore if typing in an input
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      ) {
        return;
      }

      switch (e.code) {
        case 'Space':
          e.preventDefault();
          togglePlayPause();
          break;
        case 'ArrowLeft':
          e.preventDefault();
          if (!isPlaying) stepBackward();
          break;
        case 'ArrowRight':
          e.preventDefault();
          if (!isPlaying) stepForward();
          break;
        case 'KeyI':
          e.preventDefault();
          setStartFrame(getCurrentFrame());
          break;
        case 'KeyO':
          e.preventDefault();
          setEndFrame(getCurrentFrame());
          break;
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [togglePlayPause, stepForward, stepBackward, isPlaying, setStartFrame, setEndFrame, getCurrentFrame]);

  return {
    videoRef,
    isReady,
    play,
    pause,
    togglePlayPause,
    seekToTime,
    seekToFrame,
    stepForward,
    stepBackward,
    getCurrentFrame,
    getCurrentTime,
    handlers: {
      onPlay: handlePlay,
      onPause: handlePause,
      onTimeUpdate: handleTimeUpdate,
      onSeeked: handleSeeked,
      onLoadedMetadata: handleLoadedMetadata,
    },
  };
}
