'use client';

import { useState, useCallback, useRef, useEffect } from 'react';
import type { TrackInfo } from '@/types';
import { useVideoStore } from '@/stores/videoStore';
import { getTrackColor } from '@/lib/colors';

interface TrackBarProps {
  track: TrackInfo;
  allTrackIds: number[];
  allTracks: TrackInfo[];
  onMergeSegment: (sourceId: number, targetId: number, startFrame: number, endFrame: number) => void;
  onSeekToFrame: (frame: number) => void;
}

export function TrackBar({ track, allTrackIds, allTracks, onMergeSegment, onSeekToFrame }: TrackBarProps) {
  const [hoveredSegment, setHoveredSegment] = useState<number | null>(null);
  const [dropdownSegment, setDropdownSegment] = useState<number | null>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const { metadata } = useVideoStore();
  const totalFrames = metadata?.frameCount || 1;

  // Close dropdown on outside click
  useEffect(() => {
    if (dropdownSegment === null) return;
    const handleClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setDropdownSegment(null);
      }
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [dropdownSegment]);

  // Calculate segment positions as percentages
  const segments = track.frameRanges.map(([start, end]) => ({
    left: (start / totalFrames) * 100,
    width: ((end - start + 1) / totalFrames) * 100,
    startFrame: start,
    endFrame: end,
  }));

  const handleBarClick = useCallback((e: React.MouseEvent<HTMLDivElement>) => {
    // Don't seek if clicking on an ID button or dropdown
    if ((e.target as HTMLElement).closest('[data-fixid]')) return;

    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percent = x / rect.width;
    const frame = Math.floor(percent * totalFrames);
    onSeekToFrame(frame);
  }, [totalFrames, onSeekToFrame]);

  const handleReassign = useCallback((targetId: number, startFrame: number, endFrame: number) => {
    onMergeSegment(track.trackId, targetId, startFrame, endFrame);
    setDropdownSegment(null);
  }, [track.trackId, onMergeSegment]);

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
        className="flex-1 track-bar cursor-pointer relative"
        onClick={handleBarClick}
      >
        {segments.map((segment, i) => (
          <div
            key={i}
            className="track-segment group"
            style={{
              left: `${segment.left}%`,
              width: `${segment.width}%`,
              backgroundColor: track.color,
            }}
            onMouseEnter={() => setHoveredSegment(i)}
            onMouseLeave={() => {
              if (dropdownSegment !== i) setHoveredSegment(null);
            }}
          >
            {/* Fix ID button overlay — shown on hover */}
            {(hoveredSegment === i || dropdownSegment === i) && (
              <div
                data-fixid="true"
                className="absolute inset-0 flex items-center justify-center"
              >
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    setDropdownSegment(dropdownSegment === i ? null : i);
                  }}
                  className="px-1.5 py-0.5 text-[10px] font-bold bg-black/60 hover:bg-black/80 text-white rounded leading-none"
                >
                  ID
                </button>
              </div>
            )}

            {/* Dropdown anchored to segment */}
            {dropdownSegment === i && (
              <div
                ref={dropdownRef}
                data-fixid="true"
                className="absolute left-0 top-full mt-1 bg-gray-700 rounded shadow-lg z-20 min-w-[160px]"
                onClick={(e) => e.stopPropagation()}
              >
                <button
                  onClick={() => setDropdownSegment(null)}
                  className="w-full px-3 py-2 text-left text-xs hover:bg-gray-600 rounded-t"
                >
                  Keep as Track {track.trackId}
                </button>
                {allTrackIds
                  .filter((id) => id !== track.trackId)
                  .map((id) => (
                    <button
                      key={id}
                      onClick={() => handleReassign(id, segment.startFrame, segment.endFrame)}
                      className="w-full px-3 py-2 text-left text-xs hover:bg-gray-600 flex items-center gap-2"
                    >
                      <div
                        className="w-2 h-2 rounded-full"
                        style={{ backgroundColor: getTrackColor(id) }}
                      />
                      Reassign to Track {id}
                    </button>
                  ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
