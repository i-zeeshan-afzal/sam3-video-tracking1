'use client';

import { useRef, useCallback, useEffect } from 'react';
import { FabricCanvas } from './FabricCanvas';
import { P5Canvas } from './P5Canvas';
import { PlaybackControls } from './PlaybackControls';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { useVideoPlayer } from '@/hooks/useVideoPlayer';

interface VideoPlayerProps {
  onPause?: () => void;
  onPlay?: () => void;
}

export function VideoPlayer({ onPause, onPlay }: VideoPlayerProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  const { metadata, videoUrl, isPlaying } = useVideoStore();
  const { loadEditingBoxesFromFrame, frameData } = useTrackingStore();

  const {
    videoRef,
    play,
    pause,
    stepForward,
    stepBackward,
    seekToTime,
    seekToFrame,
    getCurrentFrame,
    handlers,
  } = useVideoPlayer({
    onPlay: () => {
      onPlay?.();
    },
    onPause: () => {
      // Load editing boxes when paused
      const frame = getCurrentFrame();
      loadEditingBoxesFromFrame(frame);
      onPause?.();
    },
    onSeeked: (time, frame) => {
      if (!isPlaying) {
        loadEditingBoxesFromFrame(frame);
      }
    },
  });

  // Show edit canvas when paused, playback canvas when playing
  const showFabricCanvas = !isPlaying;
  const showP5Canvas = isPlaying;

  const hasTrackingData = frameData.size > 0;

  if (!metadata || !videoUrl) {
    return null;
  }

  return (
    <div className="space-y-4">
      {/* Video viewport */}
      <div
        ref={containerRef}
        className="video-container relative bg-black rounded-lg overflow-hidden"
        style={{
          maxWidth: metadata.width,
          aspectRatio: `${metadata.width} / ${metadata.height}`,
        }}
      >
        {/* HTML5 Video element */}
        <video
          ref={videoRef}
          src={videoUrl}
          className="w-full h-full object-contain"
          onPlay={handlers.onPlay}
          onPause={handlers.onPause}
          onTimeUpdate={handlers.onTimeUpdate}
          onSeeked={handlers.onSeeked}
          onLoadedMetadata={handlers.onLoadedMetadata}
          playsInline
          muted
        />

        {/* Canvas overlays */}
        <FabricCanvas
          containerRef={containerRef}
          visible={showFabricCanvas}
        />
        <P5Canvas
          containerRef={containerRef}
          visible={showP5Canvas && hasTrackingData}
        />
      </div>

      {/* Playback controls */}
      <PlaybackControls
        onPlay={play}
        onPause={pause}
        onStepForward={stepForward}
        onStepBackward={stepBackward}
        onSeek={seekToTime}
      />
    </div>
  );
}
