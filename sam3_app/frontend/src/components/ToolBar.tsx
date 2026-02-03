'use client';

import { useState, useCallback } from 'react';
import { MousePointer, Square, Play, RotateCcw, Search } from 'lucide-react';
import { useUIStore } from '@/stores/uiStore';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { detectObjects, startTracking, retrackFromFrame } from '@/lib/api';

interface ToolBarProps {
  onStartTracking: (taskId: string) => void;
}

export function ToolBar({ onStartTracking }: ToolBarProps) {
  const [isDetecting, setIsDetecting] = useState(false);
  const [isStartingTracking, setIsStartingTracking] = useState(false);

  const { selectedTool, setSelectedTool, setMode, setError, showConfirm } = useUIStore();
  const { metadata, currentFrame } = useVideoStore();
  const {
    textPrompt,
    setTextPrompt,
    editingBoxes,
    setEditingBoxes,
    convertEditingBoxesToDetections,
    frameData,
    clearFromFrame,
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
      setError('Please draw boxes or enter a text prompt first');
      return;
    }

    try {
      setIsStartingTracking(true);
      setMode('tracking');

      const boxes = convertEditingBoxesToDetections();
      const taskId = await startTracking(
        metadata.videoId,
        0,
        boxes,
        textPrompt.trim() || undefined,
      );

      onStartTracking(taskId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start tracking');
      setMode('editing');
    } finally {
      setIsStartingTracking(false);
    }
  }, [metadata, editingBoxes, textPrompt, convertEditingBoxesToDetections, setMode, setError, onStartTracking]);

  // Re-track from current frame
  const handleRetrack = useCallback(async () => {
    if (!metadata) return;

    if (editingBoxes.length === 0) {
      setError('Please adjust boxes first');
      return;
    }

    const confirmed = await showConfirm(
      'Re-track from here?',
      `This will discard all tracking data from frame ${currentFrame} onwards and re-process the video.`,
    );

    if (!confirmed) return;

    try {
      setIsStartingTracking(true);
      setMode('tracking');

      // Clear data from current frame
      clearFromFrame(currentFrame);

      const boxes = convertEditingBoxesToDetections();
      const taskId = await retrackFromFrame(
        metadata.videoId,
        currentFrame,
        boxes,
        textPrompt.trim() || undefined,
      );

      onStartTracking(taskId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to re-track');
      setMode('editing');
    } finally {
      setIsStartingTracking(false);
    }
  }, [metadata, editingBoxes, currentFrame, textPrompt, convertEditingBoxesToDetections, clearFromFrame, setMode, setError, showConfirm, onStartTracking]);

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
            title="Select tool"
          >
            <MousePointer className="w-5 h-5" />
          </button>
          <button
            onClick={() => setSelectedTool('draw')}
            className={`p-2 rounded ${
              selectedTool === 'draw'
                ? 'bg-teal-600'
                : 'bg-gray-700 hover:bg-gray-600'
            }`}
            title="Draw box tool"
          >
            <Square className="w-5 h-5" />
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

        {/* Tracking buttons */}
        <div className="flex gap-2">
          {hasTrackingData ? (
            <button
              onClick={handleRetrack}
              disabled={isStartingTracking}
              className="px-4 py-2 bg-orange-600 hover:bg-orange-500 rounded disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
            >
              {isStartingTracking ? (
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full spinner" />
              ) : (
                <RotateCcw className="w-4 h-4" />
              )}
              Re-track from here
            </button>
          ) : (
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
              Start Tracking
            </button>
          )}
        </div>

        {/* Box count */}
        <div className="text-sm text-gray-400">
          {editingBoxes.length} box{editingBoxes.length !== 1 ? 'es' : ''}
        </div>
      </div>
    </div>
  );
}
