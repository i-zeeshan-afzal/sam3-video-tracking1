'use client';

import { useState, useCallback } from 'react';
import { ChevronDown } from 'lucide-react';
import type { TrackInfo } from '@/types';
import { useVideoStore } from '@/stores/videoStore';

interface TrackBarProps {
  track: TrackInfo;
  allTracks: TrackInfo[];
  onMerge: (sourceId: number, targetId: number) => void;
  onSeekToFrame: (frame: number) => void;
}

export function TrackBar({ track, allTracks, onMerge, onSeekToFrame }: TrackBarProps) {
  const [showDropdown, setShowDropdown] = useState(false);

  const { metadata } = useVideoStore();
  const totalFrames = metadata?.frameCount || 1;

  // Calculate segment positions as percentages
  const segments = track.frameRanges.map(([start, end]) => ({
    left: (start / totalFrames) * 100,
    width: ((end - start + 1) / totalFrames) * 100,
  }));

  const handleBarClick = useCallback((e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percent = x / rect.width;
    const frame = Math.floor(percent * totalFrames);
    onSeekToFrame(frame);
  }, [totalFrames, onSeekToFrame]);

  const handleMerge = useCallback((targetId: number) => {
    onMerge(track.trackId, targetId);
    setShowDropdown(false);
  }, [track.trackId, onMerge]);

  return (
    <div className="flex items-center gap-3 py-2">
      {/* Track label */}
      <div
        className="w-24 flex items-center gap-2 shrink-0"
        style={{ color: track.color }}
      >
        <div
          className="w-3 h-3 rounded-full"
          style={{ backgroundColor: track.color }}
        />
        <span className="text-sm font-medium truncate">{track.label}</span>
      </div>

      {/* Track bar */}
      <div
        className="flex-1 track-bar cursor-pointer"
        onClick={handleBarClick}
      >
        {segments.map((segment, i) => (
          <div
            key={i}
            className="track-segment"
            style={{
              left: `${segment.left}%`,
              width: `${segment.width}%`,
              backgroundColor: track.color,
            }}
          />
        ))}
      </div>

      {/* Merge dropdown */}
      <div className="relative">
        <button
          onClick={() => setShowDropdown(!showDropdown)}
          className="px-2 py-1 text-xs bg-gray-700 hover:bg-gray-600 rounded flex items-center gap-1"
        >
          Fix ID
          <ChevronDown className="w-3 h-3" />
        </button>

        {showDropdown && (
          <div className="absolute right-0 top-full mt-1 bg-gray-700 rounded shadow-lg z-10 min-w-[150px]">
            <button
              onClick={() => setShowDropdown(false)}
              className="w-full px-3 py-2 text-left text-sm hover:bg-gray-600 rounded-t"
            >
              Keep as Track {track.trackId}
            </button>
            {allTracks
              .filter((t) => t.trackId !== track.trackId)
              .map((t) => (
                <button
                  key={t.trackId}
                  onClick={() => handleMerge(t.trackId)}
                  className="w-full px-3 py-2 text-left text-sm hover:bg-gray-600 flex items-center gap-2"
                >
                  <div
                    className="w-2 h-2 rounded-full"
                    style={{ backgroundColor: t.color }}
                  />
                  Merge into Track {t.trackId}
                </button>
              ))}
          </div>
        )}
      </div>
    </div>
  );
}
