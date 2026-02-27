'use client';

import { useCallback, useMemo } from 'react';
import { TrackBar } from './TrackBar';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';
import { useVideoStore } from '@/stores/videoStore';
import { mergeTracks } from '@/lib/api';

interface TrackTimelineProps {
  onSeekToFrame: (frame: number) => void;
}

export function TrackTimeline({ onSeekToFrame }: TrackTimelineProps) {
  const { tracks, mergeTracksInRange, updateTracksFromFrameData } = useTrackingStore();
  const { setError, showConfirm } = useUIStore();
  const { metadata, startFrame, endFrame } = useVideoStore();

  const totalFrames = metadata?.frameCount || 1;
  const markerStartPercent = (startFrame / Math.max(totalFrames - 1, 1)) * 100;
  const markerEndPercent = (endFrame / Math.max(totalFrames - 1, 1)) * 100;

  // Collect all track IDs for dropdown options
  const allTrackIds = useMemo(() => tracks.map((t) => t.trackId), [tracks]);

  const handleMergeSegment = useCallback(async (
    sourceId: number,
    targetId: number,
    segStartFrame: number,
    segEndFrame: number,
  ) => {
    if (!metadata) return;

    const confirmed = await showConfirm(
      'Reassign Segment?',
      `This will reassign Track ${sourceId} to Track ${targetId} for frames ${segStartFrame}–${segEndFrame}.`,
    );

    if (!confirmed) return;

    try {
      // Update backend (range-scoped merge)
      await mergeTracks(metadata.videoId, sourceId, targetId, segStartFrame, segEndFrame);

      // Update local state
      mergeTracksInRange(sourceId, targetId, segStartFrame, segEndFrame);
      updateTracksFromFrameData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reassign segment');
    }
  }, [metadata, mergeTracksInRange, updateTracksFromFrameData, setError, showConfirm]);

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
            allTrackIds={allTrackIds}
            allTracks={tracks}
            onMergeSegment={handleMergeSegment}
            onSeekToFrame={onSeekToFrame}
          />
        ))}
      </div>

      {/* Marker range indicator */}
      {metadata && (
        <div className="relative h-2 mt-2 ml-[108px] mr-[44px] rounded bg-gray-700">
          <div
            className="absolute top-0 bottom-0 bg-teal-600/40 rounded"
            style={{
              left: `${markerStartPercent}%`,
              width: `${markerEndPercent - markerStartPercent}%`,
            }}
          />
        </div>
      )}

      {/* Time markers */}
      {metadata && (
        <div className="flex justify-between text-xs text-gray-500 mt-1 pl-[108px]">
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
