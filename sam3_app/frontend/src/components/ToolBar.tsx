'use client';

import { useState, useCallback } from 'react';
import { MousePointer, Crosshair, Play, Search } from 'lucide-react';
import { useUIStore } from '@/stores/uiStore';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { detectObjects, startTracking, closeSegmentSession } from '@/lib/api';

interface ToolBarProps {
  onStartTracking: (taskId: string, startFrame: number, endFrame: number) => void;
}

export function ToolBar({ onStartTracking }: ToolBarProps) {
  const [isDetecting, setIsDetecting] = useState(false);
  const [isStartingTracking, setIsStartingTracking] = useState(false);

  const { selectedTool, setSelectedTool, setMode, setError } = useUIStore();
  const { metadata, currentFrame, startFrame, endFrame } = useVideoStore();
  const {
    textPrompt,
    setTextPrompt,
    editingBoxes,
    setEditingBoxes,
    convertEditingBoxesToDetections,
    frameData,
  } = useTrackingStore();

  // Detect objects using text prompt
  const handleDetect = useCallback(async () => {
    if (!metadata || !textPrompt.trim()) {
      setError('Please enter a text prompt');
      return;
    }

    try {
      setIsDetecting(true);
      const detections = await detectObjects(
        metadata.videoId,
        currentFrame,
        textPrompt.trim(),
      );

      // Add detected boxes to editing boxes
      const newBoxes = detections.map((det, i) => ({
        id: `det-${Date.now()}-${i}`,
        trackId: det.trackId,
        x: det.x,
        y: det.y,
        width: det.width,
        height: det.height,
        frameIndex: currentFrame,
        color: '', // Will be set by store
        isUserDrawn: false,
      }));

      // Merge with existing boxes
      setEditingBoxes([...editingBoxes, ...newBoxes]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Detection failed');
    } finally {
      setIsDetecting(false);
    }
  }, [metadata, textPrompt, currentFrame, editingBoxes, setEditingBoxes, setError]);

  // Start tracking
  const handleStartTracking = useCallback(async () => {
    if (!metadata) return;

    if (editingBoxes.length === 0 && !textPrompt.trim()) {
      setError('Please click on objects or enter a text prompt first');
      return;
    }

    try {
      setIsStartingTracking(true);
      setMode('tracking');

      // Close segment session before tracking (fire-and-forget)
      closeSegmentSession(metadata.videoId).catch(() => {});

      const boxes = convertEditingBoxesToDetections();
      const taskId = await startTracking(
        metadata.videoId,
        startFrame,
        boxes,
        textPrompt.trim() || undefined,
        500,
        endFrame,
      );

      onStartTracking(taskId, startFrame, endFrame);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start tracking');
      setMode('editing');
    } finally {
      setIsStartingTracking(false);
    }
  }, [metadata, editingBoxes, textPrompt, convertEditingBoxesToDetections, setMode, setError, onStartTracking, startFrame, endFrame]);

  const hasTrackingData = frameData.size > 0;

  return (
    <div className="bg-gray-800 rounded-lg p-4">
      <div className="flex flex-wrap items-center gap-4">
        {/* Tool selection */}
        <div className="flex gap-2">
          <button
            onClick={() => setSelectedTool('select')}
            className={`p-2 rounded ${
              selectedTool === 'select'
                ? 'bg-teal-600'
                : 'bg-gray-700 hover:bg-gray-600'
            }`}
            title="Select tool — click boxes to select, Delete to remove"
          >
            <MousePointer className="w-5 h-5" />
          </button>
          <button
            onClick={() => setSelectedTool('click')}
            className={`p-2 rounded ${
              selectedTool === 'click'
                ? 'bg-teal-600'
                : 'bg-gray-700 hover:bg-gray-600'
            }`}
            title="Click to segment — click on objects to detect them"
          >
            <Crosshair className="w-5 h-5" />
          </button>
        </div>

        {/* Divider */}
        <div className="w-px h-8 bg-gray-600" />

        {/* Text prompt */}
        <div className="flex-1 min-w-[200px] max-w-md">
          <div className="flex gap-2">
            <input
              type="text"
              value={textPrompt}
              onChange={(e) => setTextPrompt(e.target.value)}
              placeholder="Describe objects to detect (e.g., pig)..."
              className="flex-1 px-3 py-2 bg-gray-700 rounded border border-gray-600 focus:border-teal-500 focus:outline-none"
            />
            <button
              onClick={handleDetect}
              disabled={isDetecting || !textPrompt.trim()}
              className="px-3 py-2 bg-blue-600 hover:bg-blue-500 rounded disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
              title="Detect objects"
            >
              {isDetecting ? (
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full spinner" />
              ) : (
                <Search className="w-4 h-4" />
              )}
              Detect
            </button>
          </div>
        </div>

        {/* Divider */}
        <div className="w-px h-8 bg-gray-600" />

        {/* Tracking button */}
        <div className="flex gap-2">
          <button
            onClick={handleStartTracking}
            disabled={isStartingTracking}
            className="px-4 py-2 bg-green-600 hover:bg-green-500 rounded disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
          >
            {isStartingTracking ? (
              <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full spinner" />
            ) : (
              <Play className="w-4 h-4" />
            )}
            {hasTrackingData ? 'Re-run Tracking' : 'Start Tracking'}
          </button>
        </div>

        {/* Box count and range info */}
        <div className="text-sm text-gray-400">
          {editingBoxes.length} object{editingBoxes.length !== 1 ? 's' : ''}
          <span className="ml-2 text-gray-500">
            | Frames {startFrame}–{endFrame}
          </span>
        </div>
      </div>
    </div>
  );
}
