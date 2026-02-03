'use client';

import { useEffect, useRef, useCallback } from 'react';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';
import { scaleBoxToCanvas, scaleBoxToVideo, generateId } from '@/lib/utils';
import { getTrackColor } from '@/lib/colors';

interface FabricCanvasProps {
  containerRef: React.RefObject<HTMLDivElement>;
  visible: boolean;
}

export function FabricCanvas({ containerRef, visible }: FabricCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const fabricRef = useRef<fabric.Canvas | null>(null);
  const isDrawingRef = useRef(false);
  const startPointRef = useRef<{ x: number; y: number } | null>(null);
  const currentRectRef = useRef<fabric.Rect | null>(null);

  const { metadata } = useVideoStore();
  const { editingBoxes, addEditingBox, updateEditingBox, removeEditingBox, getNextTrackId } = useTrackingStore();
  const { selectedTool } = useUIStore();
  const { currentFrame } = useVideoStore();

  // Initialize canvas
  useEffect(() => {
    if (!canvasRef.current || !containerRef.current || !visible) return;

    const initCanvas = async () => {
      const fabric = (await import('fabric')).fabric;

      if (fabricRef.current) {
        fabricRef.current.dispose();
      }

      const container = containerRef.current!;
      const rect = container.getBoundingClientRect();

      const canvas = new fabric.Canvas(canvasRef.current!, {
        width: rect.width,
        height: rect.height,
        selection: selectedTool === 'select',
        backgroundColor: 'transparent',
      });

      fabricRef.current = canvas;

      // Setup event listeners
      canvas.on('object:modified', handleObjectModified);
      canvas.on('mouse:down', handleMouseDown);
      canvas.on('mouse:move', handleMouseMove);
      canvas.on('mouse:up', handleMouseUp);

      renderBoxes();
    };

    initCanvas();

    return () => {
      if (fabricRef.current) {
        fabricRef.current.dispose();
        fabricRef.current = null;
      }
    };
  }, [visible, containerRef]);

  // Update canvas size on resize
  useEffect(() => {
    if (!fabricRef.current || !containerRef.current || !visible) return;

    const handleResize = () => {
      const container = containerRef.current!;
      const rect = container.getBoundingClientRect();

      fabricRef.current!.setWidth(rect.width);
      fabricRef.current!.setHeight(rect.height);
      renderBoxes();
    };

    const observer = new ResizeObserver(handleResize);
    observer.observe(containerRef.current);

    return () => observer.disconnect();
  }, [visible, containerRef]);

  // Update selection mode when tool changes
  useEffect(() => {
    if (fabricRef.current) {
      fabricRef.current.selection = selectedTool === 'select';
    }
  }, [selectedTool]);

  // Render boxes
  const renderBoxes = useCallback(async () => {
    if (!fabricRef.current || !metadata || !containerRef.current) return;

    const fabric = (await import('fabric')).fabric;
    const canvas = fabricRef.current;
    canvas.clear();

    const rect = containerRef.current.getBoundingClientRect();
    const canvasWidth = rect.width;
    const canvasHeight = rect.height;

    for (const box of editingBoxes) {
      const scaled = scaleBoxToCanvas(
        { x: box.x, y: box.y, width: box.width, height: box.height },
        metadata.width,
        metadata.height,
        canvasWidth,
        canvasHeight,
      );

      const fabricRect = new fabric.Rect({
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

      const label = new fabric.Text(`ID: ${box.trackId}`, {
        left: scaled.x,
        top: Math.max(0, scaled.y - 20),
        fontSize: 14,
        fill: box.color,
        fontFamily: 'sans-serif',
        selectable: false,
        evented: false,
        data: { labelFor: box.id },
      });

      canvas.add(fabricRect);
      canvas.add(label);
    }

    canvas.renderAll();
  }, [editingBoxes, metadata, containerRef]);

  // Re-render when boxes change
  useEffect(() => {
    if (visible) {
      renderBoxes();
    }
  }, [editingBoxes, visible, renderBoxes]);

  // Handle object modified
  const handleObjectModified = useCallback(async (e: fabric.IEvent) => {
    if (!metadata || !e.target || !containerRef.current) return;

    const obj = e.target as fabric.Rect;
    const boxId = obj.data?.boxId;
    if (!boxId) return;

    const rect = containerRef.current.getBoundingClientRect();

    const videoBox = scaleBoxToVideo(
      {
        x: obj.left || 0,
        y: obj.top || 0,
        width: (obj.width || 0) * (obj.scaleX || 1),
        height: (obj.height || 0) * (obj.scaleY || 1),
      },
      metadata.width,
      metadata.height,
      rect.width,
      rect.height,
    );

    updateEditingBox(boxId, {
      x: videoBox.x,
      y: videoBox.y,
      width: videoBox.width,
      height: videoBox.height,
    });
  }, [metadata, containerRef, updateEditingBox]);

  // Handle mouse down (start drawing)
  const handleMouseDown = useCallback((e: fabric.IEvent) => {
    if (selectedTool !== 'draw' || !fabricRef.current) return;

    const canvas = fabricRef.current;
    const pointer = canvas.getPointer(e.e);

    isDrawingRef.current = true;
    startPointRef.current = { x: pointer.x, y: pointer.y };
  }, [selectedTool]);

  // Handle mouse move (continue drawing)
  const handleMouseMove = useCallback(async (e: fabric.IEvent) => {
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

  // Handle mouse up (finish drawing)
  const handleMouseUp = useCallback((e: fabric.IEvent) => {
    if (!isDrawingRef.current || !fabricRef.current || !metadata || !containerRef.current) return;

    const canvas = fabricRef.current;
    const pointer = canvas.getPointer(e.e);

    if (startPointRef.current) {
      const width = Math.abs(pointer.x - startPointRef.current.x);
      const height = Math.abs(pointer.y - startPointRef.current.y);

      if (width > 10 && height > 10) {
        const left = Math.min(pointer.x, startPointRef.current.x);
        const top = Math.min(pointer.y, startPointRef.current.y);

        const rect = containerRef.current.getBoundingClientRect();

        const videoBox = scaleBoxToVideo(
          { x: left, y: top, width, height },
          metadata.width,
          metadata.height,
          rect.width,
          rect.height,
        );

        const trackId = getNextTrackId();

        addEditingBox({
          trackId,
          x: videoBox.x,
          y: videoBox.y,
          width: videoBox.width,
          height: videoBox.height,
          frameIndex: currentFrame,
          isUserDrawn: true,
        });
      }
    }

    if (currentRectRef.current) {
      canvas.remove(currentRectRef.current);
      currentRectRef.current = null;
    }

    isDrawingRef.current = false;
    startPointRef.current = null;
  }, [metadata, containerRef, currentFrame, getNextTrackId, addEditingBox]);

  // Handle delete key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.key === 'Delete' || e.key === 'Backspace') && fabricRef.current) {
        const activeObject = fabricRef.current.getActiveObject();
        if (activeObject && activeObject.data?.boxId) {
          removeEditingBox(activeObject.data.boxId);
        }
      }
    };

    if (visible) {
      window.addEventListener('keydown', handleKeyDown);
      return () => window.removeEventListener('keydown', handleKeyDown);
    }
  }, [visible, removeEditingBox]);

  if (!visible) return null;

  return (
    <canvas
      ref={canvasRef}
      className={`absolute inset-0 ${selectedTool === 'draw' ? 'fabric-draw-mode' : ''}`}
      style={{ pointerEvents: visible ? 'auto' : 'none' }}
    />
  );
}
