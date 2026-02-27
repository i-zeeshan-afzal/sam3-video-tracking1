/**
 * Hook for polling tracking task status via HTTP.
 */

import { useEffect, useRef, useCallback, useState } from 'react';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';
import { getTrackingStatus, getTrackingResults } from '@/lib/api';

interface UseTrackingPollerOptions {
  onComplete?: () => void;
  onError?: (message: string) => void;
}

export function useTrackingPoller(options: UseTrackingPollerOptions = {}) {
  const [taskId, setTaskId] = useState<string | null>(null);
  const [isPolling, setIsPolling] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const trackingRangeRef = useRef<{ startFrame: number; endFrame: number } | null>(null);

  const { setFrameData, mergeFrameData, updateTracksFromFrameData } = useTrackingStore();
  const { setProgress, setError, setMode } = useUIStore();

  const stopPolling = useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    setIsPolling(false);
  }, []);

  const startPolling = useCallback((newTaskId: string, startFrame?: number, endFrame?: number) => {
    stopPolling();
    setTaskId(newTaskId);
    trackingRangeRef.current = startFrame !== undefined && endFrame !== undefined
      ? { startFrame, endFrame }
      : null;
    setIsPolling(true);
    setMode('tracking');
    setProgress({ percent: 0, message: 'Starting tracking...' });
  }, [stopPolling, setMode, setProgress]);

  useEffect(() => {
    if (!taskId || !isPolling) return;

    const poll = async () => {
      try {
        const status = await getTrackingStatus(taskId);

        setProgress({
          percent: status.progressPercent,
          message: status.message,
          currentFrame: status.currentFrame,
          totalFrames: status.totalFrames,
        });

        if (status.status === 'completed') {
          stopPolling();

          // Fetch full results
          const results = await getTrackingResults(taskId);

          // Merge or replace frame data in the store
          const range = trackingRangeRef.current;
          if (range) {
            mergeFrameData(results, range.startFrame, range.endFrame);
          } else {
            setFrameData(results);
          }
          updateTracksFromFrameData();

          setProgress({ percent: 100, message: 'Tracking complete' });
          setMode('editing');
          options.onComplete?.();
        } else if (status.status === 'error') {
          stopPolling();
          setError(status.message);
          setMode('editing');
          options.onError?.(status.message);
        } else if (status.status === 'cancelled') {
          stopPolling();
          setMode('editing');
        }
      } catch (err) {
        console.error('Polling error:', err);
      }
    };

    // Poll immediately, then every 2 seconds
    poll();
    intervalRef.current = setInterval(poll, 2000);

    return () => stopPolling();
  }, [taskId, isPolling]);

  return { startPolling, stopPolling, isPolling };
}
