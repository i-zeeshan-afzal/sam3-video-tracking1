'use client';

import { Play, Pause, SkipBack, SkipForward } from 'lucide-react';
import { useVideoStore } from '@/stores/videoStore';
import { formatTime } from '@/lib/utils';
import { RangeMarkers } from './RangeMarkers';

interface PlaybackControlsProps {
  onPlay: () => void;
  onPause: () => void;
  onStepForward: () => void;
  onStepBackward: () => void;
  onSeek: (time: number) => void;
  onSeekToFrame: (frame: number) => void;
}

export function PlaybackControls({
  onPlay,
  onPause,
  onStepForward,
  onStepBackward,
  onSeek,
  onSeekToFrame,
}: PlaybackControlsProps) {
  const { metadata, isPlaying, currentTime, currentFrame } = useVideoStore();

  if (!metadata) return null;

  const handleSeekChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const time = parseFloat(e.target.value);
    onSeek(time);
  };

  return (
    <div className="bg-gray-800 rounded-lg p-4">
      <div className="flex items-center gap-4 mb-3">
        {/* Step back */}
        <button
          onClick={onStepBackward}
          disabled={isPlaying}
          className="p-2 rounded hover:bg-gray-700 disabled:opacity-50 disabled:cursor-not-allowed"
          title="Step back (Arrow Left)"
        >
          <SkipBack className="w-5 h-5" />
        </button>

        {/* Play/Pause */}
        <button
          onClick={isPlaying ? onPause : onPlay}
          className="p-3 rounded-full bg-teal-600 hover:bg-teal-500"
          title="Play/Pause (Space)"
        >
          {isPlaying ? (
            <Pause className="w-6 h-6" />
          ) : (
            <Play className="w-6 h-6 ml-0.5" />
          )}
        </button>

        {/* Step forward */}
        <button
          onClick={onStepForward}
          disabled={isPlaying}
          className="p-2 rounded hover:bg-gray-700 disabled:opacity-50 disabled:cursor-not-allowed"
          title="Step forward (Arrow Right)"
        >
          <SkipForward className="w-5 h-5" />
        </button>

        {/* Time display */}
        <div className="ml-auto text-sm text-gray-400">
          <span className="font-mono">
            {formatTime(currentTime)} / {formatTime(metadata.durationSeconds)}
          </span>
          <span className="ml-3 text-gray-500">
            Frame {currentFrame} / {metadata.frameCount - 1}
          </span>
        </div>
      </div>

      {/* Seek slider */}
      <input
        type="range"
        min={0}
        max={metadata.durationSeconds}
        step={1 / metadata.fps}
        value={currentTime}
        onChange={handleSeekChange}
        className="w-full"
      />

      {/* Range markers */}
      <RangeMarkers onSeekToFrame={onSeekToFrame} />
    </div>
  );
}
