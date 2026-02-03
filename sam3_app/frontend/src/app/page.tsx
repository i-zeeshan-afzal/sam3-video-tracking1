'use client';

import { useCallback, useEffect } from 'react';
import { VideoUploader } from '@/components/VideoUploader';
import { VideoPlayer } from '@/components/VideoPlayer';
import { ToolBar } from '@/components/ToolBar';
import { TrackTimeline } from '@/components/TrackTimeline';
import { ExportPanel } from '@/components/ExportPanel';
import { ProgressBar } from '@/components/ProgressBar';
import { ConfirmDialog } from '@/components/ConfirmDialog';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';
import { useWebSocket } from '@/hooks/useWebSocket';
import { frameToTime } from '@/lib/utils';

export default function Home() {
  const { metadata, setIsPlaying } = useVideoStore();
  const { loadEditingBoxesFromFrame, updateTracksFromFrameData } = useTrackingStore();
  const { mode, setMode, setError } = useUIStore();

  // WebSocket connection
  const { isConnected, startTracking } = useWebSocket({
    videoId: metadata?.videoId || null,
    onConnect: () => {
      console.log('WebSocket connected');
    },
    onDisconnect: () => {
      console.log('WebSocket disconnected');
    },
    onError: (error) => {
      console.error('WebSocket error:', error);
    },
  });

  // Handle tracking start
  const handleStartTracking = useCallback((taskId: string) => {
    startTracking(taskId);
  }, [startTracking]);

  // Handle seek from timeline
  const handleSeekToFrame = useCallback((frame: number) => {
    if (!metadata) return;

    // Pause video and seek
    setIsPlaying(false);

    // Get video element and seek
    const video = document.querySelector('video');
    if (video) {
      video.currentTime = frameToTime(frame, metadata.fps);
    }

    // Load boxes for that frame
    loadEditingBoxesFromFrame(frame);
  }, [metadata, setIsPlaying, loadEditingBoxesFromFrame]);

  // Handle video pause
  const handlePause = useCallback(() => {
    if (mode === 'tracking') return;
    setMode('editing');
  }, [mode, setMode]);

  // Handle video play
  const handlePlay = useCallback(() => {
    if (mode === 'tracking') return;
    setMode('playing');
  }, [mode, setMode]);

  // Update tracks when tracking completes
  useEffect(() => {
    if (mode === 'editing') {
      updateTracksFromFrameData();
    }
  }, [mode, updateTracksFromFrameData]);

  return (
    <main className="min-h-screen p-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <header className="text-center mb-8">
          <h1 className="text-3xl font-bold text-white mb-2">
            SAM3 Video Tracker
          </h1>
          <p className="text-gray-400">
            Upload a video, draw bounding boxes, and track objects
          </p>
          {metadata && (
            <div className="text-sm text-gray-500 mt-2">
              {metadata.fileName} | {metadata.width}x{metadata.height} | {metadata.frameCount} frames | {metadata.fps.toFixed(1)} fps
            </div>
          )}
        </header>

        {/* Main content */}
        {!metadata ? (
          <VideoUploader />
        ) : (
          <div className="space-y-4">
            {/* Toolbar */}
            <ToolBar onStartTracking={handleStartTracking} />

            {/* Video player */}
            <VideoPlayer
              onPause={handlePause}
              onPlay={handlePlay}
            />

            {/* Track timeline */}
            <TrackTimeline onSeekToFrame={handleSeekToFrame} />

            {/* Export panel */}
            <ExportPanel />

            {/* Progress bar */}
            <ProgressBar />
          </div>
        )}

        {/* Confirm dialog */}
        <ConfirmDialog />

        {/* Connection status (debug) */}
        {metadata && (
          <div className="fixed bottom-4 right-4 text-xs">
            <span className={`inline-block w-2 h-2 rounded-full mr-2 ${
              isConnected ? 'bg-green-500' : 'bg-red-500'
            }`} />
            {isConnected ? 'Connected' : 'Disconnected'}
          </div>
        )}
      </div>
    </main>
  );
}
