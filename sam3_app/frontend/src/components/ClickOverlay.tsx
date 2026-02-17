'use client';

import { useRef, useCallback, useEffect, useState } from 'react';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';
import { scaleBoxToCanvas, canvasToVideo } from '@/lib/utils';
import { segmentClick } from '@/lib/api';
import { getTrackColor } from '@/lib/colors';

interface ClickOverlayProps {
  containerRef: React.RefObject<HTMLDivElement>;
  visible: boolean;
}

export function ClickOverlay({ containerRef, visible }: ClickOverlayProps) {
  const [isSegmenting, setIsSegmenting] = useState(false);
  const [selectedBoxId, setSelectedBoxId] = useState<string | null>(null);
  const overlayRef = useRef<HTMLDivElement>(null);

  const { metadata } = useVideoStore();
  const { editingBoxes, addEditingBox, removeEditingBox, getNextTrackId } = useTrackingStore();
  const { selectedTool, setError } = useUIStore();
  const { currentFrame } = useVideoStore();

  // Handle click on the overlay (not on a box)
  const handleOverlayClick = useCallback(async (e: React.MouseEvent<HTMLDivElement>) => {
    if (selectedTool !== 'click' || !metadata || !containerRef.current || isSegmenting) return;

    // Ignore clicks on box elements
    if ((e.target as HTMLElement).dataset.boxId) {
      return;
    }

    const rect = containerRef.current.getBoundingClientRect();
    const canvasX = e.clientX - rect.left;
    const canvasY = e.clientY - rect.top;

    // Convert to video pixel coords
    const videoPoint = canvasToVideo(
      canvasX, canvasY,
      metadata.width, metadata.height,
      rect.width, rect.height,
    );

    const objId = getNextTrackId();

    try {
      setIsSegmenting(true);
      setSelectedBoxId(null);

      const result = await segmentClick(
        metadata.videoId, currentFrame,
        videoPoint.x, videoPoint.y, objId,
      );

      addEditingBox({
        trackId: result.objId,
        x: result.box.x,
        y: result.box.y,
        width: result.box.width,
        height: result.box.height,
        frameIndex: currentFrame,
        isUserDrawn: false,
      });
    } catch (err) {
      console.error('Segment click failed:', err);
      setError(err instanceof Error ? err.message : 'Segmentation failed');
    } finally {
      setIsSegmenting(false);
    }
  }, [selectedTool, metadata, containerRef, isSegmenting, currentFrame, getNextTrackId, addEditingBox, setError]);

  // Handle click on a box (select it)
  const handleBoxClick = useCallback((e: React.MouseEvent, boxId: string) => {
    e.stopPropagation();
    setSelectedBoxId(prev => prev === boxId ? null : boxId);
  }, []);

  // Handle Delete key to remove selected box
  useEffect(() => {
    if (!visible) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.key === 'Delete' || e.key === 'Backspace') && selectedBoxId) {
        removeEditingBox(selectedBoxId);
        setSelectedBoxId(null);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [visible, selectedBoxId, removeEditingBox]);

  if (!visible || !metadata || !containerRef.current) return null;

  const containerRect = containerRef.current.getBoundingClientRect();
  const canvasWidth = containerRect.width;
  const canvasHeight = containerRect.height;

  return (
    <div
      ref={overlayRef}
      className="absolute inset-0"
      style={{
        cursor: selectedTool === 'click'
          ? (isSegmenting ? 'wait' : 'crosshair')
          : 'default',
        pointerEvents: 'auto',
      }}
      onClick={handleOverlayClick}
    >
      {/* Render bounding boxes */}
      {editingBoxes.map((box) => {
        const scaled = scaleBoxToCanvas(
          { x: box.x, y: box.y, width: box.width, height: box.height },
          metadata.width,
          metadata.height,
          canvasWidth,
          canvasHeight,
        );

        const color = box.color || getTrackColor(box.trackId);
        const isSelected = selectedBoxId === box.id;

        return (
          <div key={box.id}>
            {/* Box */}
            <div
              data-box-id={box.id}
              onClick={(e) => handleBoxClick(e, box.id)}
              style={{
                position: 'absolute',
                left: scaled.x,
                top: scaled.y,
                width: scaled.width,
                height: scaled.height,
                border: `2px solid ${color}`,
                borderStyle: isSelected ? 'solid' : 'solid',
                boxShadow: isSelected ? `0 0 0 2px white, 0 0 0 4px ${color}` : 'none',
                backgroundColor: `${color}20`,
                cursor: 'pointer',
                pointerEvents: 'auto',
              }}
            />
            {/* Label */}
            <div
              style={{
                position: 'absolute',
                left: scaled.x,
                top: Math.max(0, scaled.y - 22),
                fontSize: 12,
                fontWeight: 600,
                color: color,
                textShadow: '0 0 3px rgba(0,0,0,0.8)',
                pointerEvents: 'none',
                userSelect: 'none',
              }}
            >
              ID: {box.trackId}
            </div>
          </div>
        );
      })}

      {/* Loading indicator */}
      {isSegmenting && (
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div className="bg-black/60 rounded-lg px-4 py-2 text-white text-sm flex items-center gap-2">
            <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full spinner" />
            Segmenting...
          </div>
        </div>
      )}
    </div>
  );
}
