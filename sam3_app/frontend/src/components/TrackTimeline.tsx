'use client';

import { useCallback } from 'react';
import { TrackBar } from './TrackBar';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';
import { useVideoStore } from '@/stores/videoStore';
import { mergeTracks } from '@/lib/api';

interface TrackTimelineProps {
  onSeekToFrame: (frame: number) => void;
}

export function TrackTimeline({ onSeekToFrame }: TrackTimelineProps) {
  const { tracks, mergeTracks: mergeTracksLocal, updateTracksFromFrameData } = useTrackingStore();
  const { setError, showConfirm } = useUIStore();
  const { metadata } = useVideoStore();

  const handleMerge = useCallback(async (sourceId: number, targetId: number) => {
    if (!metadata) return;

    const confirmed = await showConfirm(
      'Merge Tracks?',
      `This will merge Track ${sourceId} into Track ${targetId}. All detections from Track ${sourceId} will be reassigned.`,
    );

    if (!confirmed) return;

    try {
      // Update backend
      await mergeTracks(metadata.videoId, sourceId, targetId);

      // Update local state
      mergeTracksLocal(sourceId, targetId);
      updateTracksFromFrameData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to merge tracks');
    }
  }, [metadata, mergeTracksLocal, updateTracksFromFrameData, setError, showConfirm]);

  if (tracks.length === 0) {
    return (
      <div className="bg-gray-800 rounded-lg p-4">
        <p className="text-gray-400 text-center">
          No tracks yet. Run tracking to see the timeline.
        </p>
      </div>
    );
  }

  return (
    <div className="bg-gray-800 rounded-lg p-4">
      <h3 className="text-sm font-semibold text-gray-400 mb-3">Track Timeline</h3>
      <div className="space-y-1">
        {tracks.map((track) => (
          <TrackBar
            key={track.trackId}
            track={track}
            allTracks={tracks}
            onMerge={handleMerge}
            onSeekToFrame={onSeekToFrame}
          />
        ))}
      </div>

      {/* Time markers */}
      {metadata && (
        <div className="flex justify-between text-xs text-gray-500 mt-2 pl-[108px]">
          <span>0s</span>
          <span>{Math.round(metadata.durationSeconds / 4)}s</span>
          <span>{Math.round(metadata.durationSeconds / 2)}s</span>
          <span>{Math.round((metadata.durationSeconds * 3) / 4)}s</span>
          <span>{Math.round(metadata.durationSeconds)}s</span>
        </div>
      )}
    </div>
  );
}
