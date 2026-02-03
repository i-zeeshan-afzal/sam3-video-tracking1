/**
 * Fabric.js canvas lifecycle hook.
 */

import { useRef, useEffect, useCallback, useState } from 'react';
import { useTrackingStore } from '@/stores/trackingStore';
import { useVideoStore } from '@/stores/videoStore';
import { useUIStore } from '@/stores/uiStore';
import { scaleBoxToCanvas, scaleBoxToVideo } from '@/lib/utils';
import { getTrackColor } from '@/lib/colors';
import type { BoundingBox } from '@/types';

interface UseFabricCanvasOptions {
  canvasId: string;
  onBoxCreated?: (box: BoundingBox) => void;
  onBoxUpdated?: (id: string, updates: Partial<BoundingBox>) => void;
  onBoxDeleted?: (id: string) => void;
}

export function useFabricCanvas({
  canvasId,
  onBoxCreated,
  onBoxUpdated,
  onBoxDeleted,
}: UseFabricCanvasOptions) {
  const fabricRef = useRef<fabric.Canvas | null>(null);
  const [isReady, setIsReady] = useState(false);
  const isDrawingRef = useRef(false);
  const startPointRef = useRef<{ x: number; y: number } | null>(null);
  const currentRectRef = useRef<fabric.Rect | null>(null);

  const { metadata } = useVideoStore();
  const { editingBoxes, addEditingBox, updateEditingBox, removeEditingBox } = useTrackingStore();
  const { selectedTool, getNextTrackId } = useUIStore();

  const [canvasSize, setCanvasSize] = useState({ width: 0, height: 0 });

  // Initialize canvas
  const initCanvas = useCallback(async (
    containerWidth: number,
    containerHeight: number,
  ) => {
    // Dynamic import fabric.js (client-side only)
    const fabric = (await import('fabric')).fabric;

    // Clean up existing canvas
    if (fabricRef.current) {
      fabricRef.current.dispose();
    }

    const canvas = new fabric.Canvas(canvasId, {
      width: containerWidth,
      height: containerHeight,
      selection: true,
      backgroundColor: 'transparent',
    });

    fabricRef.current = canvas;
    setCanvasSize({ width: containerWidth, height: containerHeight });
    setIsReady(true);

    return canvas;
  }, [canvasId]);

  // Update canvas size
  const updateSize = useCallback((width: number, height: number) => {
    if (fabricRef.current) {
      fabricRef.current.setWidth(width);
      fabricRef.current.setHeight(height);
      setCanvasSize({ width, height });
      renderBoxes();
    }
  }, []);

  // Create a fabric rect from a bounding box
  const createFabricRect = useCallback(async (
    box: BoundingBox,
    videoWidth: number,
    videoHeight: number,
    canvasWidth: number,
    canvasHeight: number,
  ) => {
    const fabric = (await import('fabric')).fabric;

    const scaled = scaleBoxToCanvas(
      { x: box.x, y: box.y, width: box.width, height: box.height },
      videoWidth,
      videoHeight,
      canvasWidth,
      canvasHeight,
    );

    const rect = new fabric.Rect({
      left: scaled.x,
      top: scaled.y,
      width: scaled.width,
      height: scaled.height,
      fill: 'transparent',
      stroke: box.color,
      strokeWidth: 2,
      cornerColor: box.color,
      cornerSize: 8,
      transparentCorners: false,
      hasRotatingPoint: false,
      lockRotation: true,
      data: { boxId: box.id, trackId: box.trackId },
    });

    // Add label
    const label = new fabric.Text(`ID: ${box.trackId}`, {
      left: scaled.x,
      top: scaled.y - 20,
      fontSize: 14,
      fill: box.color,
      fontFamily: 'sans-serif',
      selectable: false,
      evented: false,
      data: { labelFor: box.id },
    });

    return { rect, label };
  }, []);

  // Render all boxes
  const renderBoxes = useCallback(async () => {
    if (!fabricRef.current || !metadata) return;

    const canvas = fabricRef.current;
    canvas.clear();

    for (const box of editingBoxes) {
      const { rect, label } = await createFabricRect(
        box,
        metadata.width,
        metadata.height,
        canvasSize.width,
        canvasSize.height,
      );
      canvas.add(rect);
      canvas.add(label);
    }

    canvas.renderAll();
  }, [editingBoxes, metadata, canvasSize, createFabricRect]);

  // Handle object modification
  const handleObjectModified = useCallback((e: fabric.IEvent) => {
    if (!metadata || !e.target) return;

    const obj = e.target as fabric.Rect;
    const boxId = obj.data?.boxId;
    if (!boxId) return;

    // Convert back to video coordinates
    const videoBox = scaleBoxToVideo(
      {
        x: obj.left || 0,
        y: obj.top || 0,
        width: (obj.width || 0) * (obj.scaleX || 1),
        height: (obj.height || 0) * (obj.scaleY || 1),
      },
      metadata.width,
      metadata.height,
      canvasSize.width,
      canvasSize.height,
    );

    updateEditingBox(boxId, {
      x: videoBox.x,
      y: videoBox.y,
      width: videoBox.width,
      height: videoBox.height,
    });

    onBoxUpdated?.(boxId, videoBox);
  }, [metadata, canvasSize, updateEditingBox, onBoxUpdated]);

  // Handle drawing new box
  const startDrawing = useCallback((e: fabric.IEvent) => {
    if (selectedTool !== 'draw' || !fabricRef.current) return;

    const canvas = fabricRef.current;
    const pointer = canvas.getPointer(e.e);

    isDrawingRef.current = true;
    startPointRef.current = { x: pointer.x, y: pointer.y };
  }, [selectedTool]);

  const continueDrawing = useCallback(async (e: fabric.IEvent) => {
    if (!isDrawingRef.current || !fabricRef.current || !startPointRef.current) return;

    const fabric = (await import('fabric')).fabric;
    const canvas = fabricRef.current;
    const pointer = canvas.getPointer(e.e);

    const width = Math.abs(pointer.x - startPointRef.current.x);
    const height = Math.abs(pointer.y - startPointRef.current.y);
    const left = Math.min(pointer.x, startPointRef.current.x);
    const top = Math.min(pointer.y, startPointRef.current.y);

    if (currentRectRef.current) {
      canvas.remove(currentRectRef.current);
    }

    const rect = new fabric.Rect({
      left,
      top,
      width,
      height,
      fill: 'transparent',
      stroke: '#00FF00',
      strokeWidth: 2,
      strokeDashArray: [5, 5],
      selectable: false,
      evented: false,
    });

    canvas.add(rect);
    currentRectRef.current = rect;
    canvas.renderAll();
  }, []);

  const finishDrawing = useCallback((e: fabric.IEvent) => {
    if (!isDrawingRef.current || !fabricRef.current || !metadata) return;

    const canvas = fabricRef.current;
    const pointer = canvas.getPointer(e.e);

    if (startPointRef.current) {
      const width = Math.abs(pointer.x - startPointRef.current.x);
      const height = Math.abs(pointer.y - startPointRef.current.y);

      // Only create box if it has minimum size
      if (width > 10 && height > 10) {
        const left = Math.min(pointer.x, startPointRef.current.x);
        const top = Math.min(pointer.y, startPointRef.current.y);

        // Convert to video coordinates
        const videoBox = scaleBoxToVideo(
          { x: left, y: top, width, height },
          metadata.width,
          metadata.height,
          canvasSize.width,
          canvasSize.height,
        );

        const trackId = useTrackingStore.getState().getNextTrackId();

        const newBox: Omit<BoundingBox, 'id' | 'color'> = {
          trackId,
          x: videoBox.x,
          y: videoBox.y,
          width: videoBox.width,
          height: videoBox.height,
          frameIndex: useVideoStore.getState().currentFrame,
          isUserDrawn: true,
        };

        addEditingBox(newBox);
        onBoxCreated?.(newBox as BoundingBox);
      }
    }

    // Clean up
    if (currentRectRef.current) {
      canvas.remove(currentRectRef.current);
      currentRectRef.current = null;
    }

    isDrawingRef.current = false;
    startPointRef.current = null;

    // Re-render boxes
    renderBoxes();
  }, [metadata, canvasSize, addEditingBox, onBoxCreated, renderBoxes]);

  // Handle delete key
  const handleKeyDown = useCallback((e: KeyboardEvent) => {
    if (e.key === 'Delete' || e.key === 'Backspace') {
      if (!fabricRef.current) return;

      const activeObject = fabricRef.current.getActiveObject();
      if (activeObject && activeObject.data?.boxId) {
        const boxId = activeObject.data.boxId;
        removeEditingBox(boxId);
        onBoxDeleted?.(boxId);
        renderBoxes();
      }
    }
  }, [removeEditingBox, onBoxDeleted, renderBoxes]);

  // Setup event listeners
  useEffect(() => {
    if (!fabricRef.current) return;

    const canvas = fabricRef.current;

    canvas.on('object:modified', handleObjectModified);
    canvas.on('mouse:down', startDrawing);
    canvas.on('mouse:move', continueDrawing);
    canvas.on('mouse:up', finishDrawing);

    window.addEventListener('keydown', handleKeyDown);

    return () => {
      canvas.off('object:modified', handleObjectModified);
      canvas.off('mouse:down', startDrawing);
      canvas.off('mouse:move', continueDrawing);
      canvas.off('mouse:up', finishDrawing);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [handleObjectModified, startDrawing, continueDrawing, finishDrawing, handleKeyDown]);

  // Re-render when boxes change
  useEffect(() => {
    if (isReady) {
      renderBoxes();
    }
  }, [editingBoxes, isReady, renderBoxes]);

  // Cleanup
  useEffect(() => {
    return () => {
      if (fabricRef.current) {
        fabricRef.current.dispose();
        fabricRef.current = null;
      }
    };
  }, []);

  return {
    fabricRef,
    isReady,
    initCanvas,
    updateSize,
    renderBoxes,
    canvasSize,
  };
}
