'use client';

import { useEffect, useRef, useCallback } from 'react';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { scaleBoxToCanvas } from '@/lib/utils';
import { hexToRgb } from '@/lib/colors';

interface P5CanvasProps {
  containerRef: React.RefObject<HTMLDivElement>;
  visible: boolean;
}

export function P5Canvas({ containerRef, visible }: P5CanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const p5Ref = useRef<p5 | null>(null);
  const animationRef = useRef<number | null>(null);

  const { metadata, currentFrame, isPlaying } = useVideoStore();
  const { getFrameData } = useTrackingStore();

  // Draw function
  const draw = useCallback(() => {
    if (!canvasRef.current || !metadata || !containerRef.current) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const rect = containerRef.current.getBoundingClientRect();

    // Resize canvas if needed
    if (canvas.width !== rect.width || canvas.height !== rect.height) {
      canvas.width = rect.width;
      canvas.height = rect.height;
    }

    // Clear canvas
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // Get detections for current frame
    const detections = getFrameData(currentFrame);

    // Draw each detection
    for (const det of detections) {
      const scaled = scaleBoxToCanvas(
        { x: det.x, y: det.y, width: det.width, height: det.height },
        metadata.width,
        metadata.height,
        canvas.width,
        canvas.height,
      );

      const color = det.trackId !== undefined
        ? getColorForTrack(det.trackId)
        : '#FF6B6B';

      // Draw box
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.strokeRect(scaled.x, scaled.y, scaled.width, scaled.height);

      // Draw label background
      const label = `ID: ${det.trackId}`;
      ctx.font = '14px sans-serif';
      const textMetrics = ctx.measureText(label);
      const textHeight = 14;
      const padding = 4;

      ctx.fillStyle = color;
      ctx.fillRect(
        scaled.x,
        Math.max(0, scaled.y - textHeight - padding * 2),
        textMetrics.width + padding * 2,
        textHeight + padding * 2,
      );

      // Draw label text
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText(
        label,
        scaled.x + padding,
        Math.max(textHeight, scaled.y - padding),
      );
    }
  }, [metadata, currentFrame, getFrameData, containerRef]);

  // Get color for track ID
  const getColorForTrack = useCallback((trackId: number) => {
    const colors = [
      '#FF6B6B', '#4ECDC4', '#45B7D1', '#96CEB4', '#FFEAA7',
      '#DDA0DD', '#98D8C8', '#F7DC6F', '#BB8FCE', '#F0B27A',
    ];
    return colors[trackId % colors.length];
  }, []);

  // Animation loop
  useEffect(() => {
    if (!visible) {
      if (animationRef.current) {
        cancelAnimationFrame(animationRef.current);
        animationRef.current = null;
      }
      return;
    }

    const animate = () => {
      draw();
      animationRef.current = requestAnimationFrame(animate);
    };

    animate();

    return () => {
      if (animationRef.current) {
        cancelAnimationFrame(animationRef.current);
      }
    };
  }, [visible, draw]);

  // Handle resize
  useEffect(() => {
    if (!containerRef.current || !visible) return;

    const handleResize = () => {
      if (canvasRef.current && containerRef.current) {
        const rect = containerRef.current.getBoundingClientRect();
        canvasRef.current.width = rect.width;
        canvasRef.current.height = rect.height;
        draw();
      }
    };

    const observer = new ResizeObserver(handleResize);
    observer.observe(containerRef.current);

    return () => observer.disconnect();
  }, [visible, containerRef, draw]);

  if (!visible) return null;

  return (
    <canvas
      ref={canvasRef}
      className="absolute inset-0 pointer-events-none"
    />
  );
}
