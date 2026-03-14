'use client';

import { useRef, useCallback, useEffect, useState } from 'react';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';

interface RangeMarkersProps {
  onSeekToFrame: (frame: number) => void;
}

export function RangeMarkers({ onSeekToFrame }: RangeMarkersProps) {
  const trackRef = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<'start' | 'end' | null>(null);

  const {
    metadata,
    startFrame,
    endFrame,
    currentFrame,
    setStartFrame,
    setEndFrame,
  } = useVideoStore();

  const { loadEditingBoxesFromFrame } = useTrackingStore();

  if (!metadata) return null;

  const totalFrames = metadata.frameCount;
  const startPercent = (startFrame / Math.max(totalFrames - 1, 1)) * 100;
  const endPercent = (endFrame / Math.max(totalFrames - 1, 1)) * 100;
  const currentPercent = (currentFrame / Math.max(totalFrames - 1, 1)) * 100;

  const frameFromMouseEvent = useCallback(
    (clientX: number) => {
      if (!trackRef.current) return 0;
      const rect = trackRef.current.getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
      return Math.round(ratio * (totalFrames - 1));
    },
    [totalFrames],
  );

  // Seek and load editing boxes for a frame
  const seekAndLoad = useCallback(
    (frame: number) => {
      onSeekToFrame(frame);
      loadEditingBoxesFromFrame(frame);
    },
    [onSeekToFrame, loadEditingBoxesFromFrame],
  );

  // Global mouse handlers for dragging
  useEffect(() => {
    if (!dragging) return;

    const handleMouseMove = (e: MouseEvent) => {
      const frame = frameFromMouseEvent(e.clientX);
      if (dragging === 'start') {
        setStartFrame(frame);
        // Live seek while dragging start marker
        onSeekToFrame(frame);
      } else {
        setEndFrame(frame);
      }
    };

    const handleMouseUp = (e: MouseEvent) => {
      const frame = frameFromMouseEvent(e.clientX);
      if (dragging === 'start') {
        const clampedFrame = Math.max(0, Math.min(frame, endFrame - 1));
        seekAndLoad(clampedFrame);
      }
      setDragging(null);
    };

    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseup', handleMouseUp);
    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleMouseUp);
    };
  }, [dragging, frameFromMouseEvent, onSeekToFrame, seekAndLoad, setStartFrame, setEndFrame, startFrame, endFrame, totalFrames]);

  const handleSetStartHere = () => {
    setStartFrame(currentFrame);
    seekAndLoad(currentFrame);
  };

  const handleSetEndHere = () => {
    setEndFrame(currentFrame);
  };

  return (
    <div className="mt-2">
      {/* Buttons row with manual inputs */}
      <div className="flex items-center justify-between mb-1">
        <div className="flex items-center gap-1">
          <button
            onClick={handleSetStartHere}
            className="text-xs px-2 py-0.5 rounded bg-gray-700 hover:bg-gray-600 text-teal-400"
            title="Set start marker to current frame (I)"
          >
            Set Start Here
          </button>
          <input
            type="number"
            min={0}
            max={endFrame - 1}
            value={startFrame}
            onChange={(e) => {
              const v = Math.max(0, Math.min(Number(e.target.value), endFrame - 1));
              setStartFrame(v);
              seekAndLoad(v);
            }}
            className="w-16 text-xs px-1 py-0.5 rounded bg-gray-800 border border-gray-600 text-teal-400 text-center [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
          />
        </div>
        <span className="text-xs text-gray-500">
          Range: {startFrame} — {endFrame} ({endFrame - startFrame + 1} frames)
        </span>
        <div className="flex items-center gap-1">
          <input
            type="number"
            min={startFrame + 1}
            max={totalFrames - 1}
            value={endFrame}
            onChange={(e) => {
              const v = Math.max(startFrame + 1, Math.min(Number(e.target.value), totalFrames - 1));
              setEndFrame(v);
            }}
            className="w-16 text-xs px-1 py-0.5 rounded bg-gray-800 border border-gray-600 text-orange-400 text-center [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
          />
          <button
            onClick={handleSetEndHere}
            className="text-xs px-2 py-0.5 rounded bg-gray-700 hover:bg-gray-600 text-orange-400"
            title="Set end marker to current frame (O)"
          >
            Set End Here
          </button>
        </div>
      </div>

      {/* Track */}
      <div
        ref={trackRef}
        className="relative h-6 bg-gray-700 rounded cursor-pointer select-none"
      >
        {/* Dimmed region before start */}
        <div
          className="absolute top-0 bottom-0 left-0 bg-gray-800/60 rounded-l"
          style={{ width: `${startPercent}%` }}
        />

        {/* Active region */}
        <div
          className="absolute top-0 bottom-0 bg-teal-900/30"
          style={{ left: `${startPercent}%`, width: `${endPercent - startPercent}%` }}
        />

        {/* Dimmed region after end */}
        <div
          className="absolute top-0 bottom-0 right-0 bg-gray-800/60 rounded-r"
          style={{ width: `${100 - endPercent}%` }}
        />

        {/* Current frame indicator */}
        <div
          className="absolute top-0 bottom-0 w-px bg-white/40"
          style={{ left: `${currentPercent}%` }}
        />

        {/* Start marker */}
        <div
          className="absolute top-0 bottom-0 flex items-center"
          style={{ left: `${startPercent}%`, transform: 'translateX(-50%)' }}
          onMouseDown={(e) => { e.preventDefault(); setDragging('start'); }}
        >
          <div
            className={`w-3 h-6 rounded-sm cursor-grab ${
              dragging === 'start' ? 'bg-teal-300 cursor-grabbing' : 'bg-teal-500 hover:bg-teal-400'
            }`}
          />
        </div>

        {/* End marker */}
        <div
          className="absolute top-0 bottom-0 flex items-center"
          style={{ left: `${endPercent}%`, transform: 'translateX(-50%)' }}
          onMouseDown={(e) => { e.preventDefault(); setDragging('end'); }}
        >
          <div
            className={`w-3 h-6 rounded-sm cursor-grab ${
              dragging === 'end' ? 'bg-orange-300 cursor-grabbing' : 'bg-orange-500 hover:bg-orange-400'
            }`}
          />
        </div>
      </div>

      {/* Frame labels */}
      <div className="flex justify-between text-xs text-gray-500 mt-0.5">
        <span className="text-teal-500">{startFrame}</span>
        <span className="text-orange-500">{endFrame}</span>
      </div>
    </div>
  );
}
