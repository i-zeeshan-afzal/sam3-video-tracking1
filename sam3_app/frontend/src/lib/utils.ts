/**
 * Utility functions.
 */

/**
 * Convert video time to frame index.
 */
export function timeToFrame(currentTime: number, fps: number): number {
  return Math.floor(currentTime * fps);
}

/**
 * Convert frame index to video time.
 */
export function frameToTime(frameIndex: number, fps: number): number {
  return frameIndex / fps;
}

/**
 * Format time as MM:SS or HH:MM:SS.
 */
export function formatTime(seconds: number): string {
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);

  if (hrs > 0) {
    return `${hrs}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  }
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

/**
 * Convert absolute pixel coordinates to canvas coordinates.
 */
export function videoToCanvas(
  videoX: number,
  videoY: number,
  videoWidth: number,
  videoHeight: number,
  canvasWidth: number,
  canvasHeight: number,
): { x: number; y: number } {
  const scaleX = canvasWidth / videoWidth;
  const scaleY = canvasHeight / videoHeight;
  return {
    x: videoX * scaleX,
    y: videoY * scaleY,
  };
}

/**
 * Convert canvas coordinates to absolute pixel coordinates.
 */
export function canvasToVideo(
  canvasX: number,
  canvasY: number,
  videoWidth: number,
  videoHeight: number,
  canvasWidth: number,
  canvasHeight: number,
): { x: number; y: number } {
  const scaleX = videoWidth / canvasWidth;
  const scaleY = videoHeight / canvasHeight;
  return {
    x: canvasX * scaleX,
    y: canvasY * scaleY,
  };
}

/**
 * Scale a bounding box from video coordinates to canvas coordinates.
 */
export function scaleBoxToCanvas(
  box: { x: number; y: number; width: number; height: number },
  videoWidth: number,
  videoHeight: number,
  canvasWidth: number,
  canvasHeight: number,
): { x: number; y: number; width: number; height: number } {
  const scaleX = canvasWidth / videoWidth;
  const scaleY = canvasHeight / videoHeight;
  return {
    x: box.x * scaleX,
    y: box.y * scaleY,
    width: box.width * scaleX,
    height: box.height * scaleY,
  };
}

/**
 * Scale a bounding box from canvas coordinates to video coordinates.
 */
export function scaleBoxToVideo(
  box: { x: number; y: number; width: number; height: number },
  videoWidth: number,
  videoHeight: number,
  canvasWidth: number,
  canvasHeight: number,
): { x: number; y: number; width: number; height: number } {
  const scaleX = videoWidth / canvasWidth;
  const scaleY = videoHeight / canvasHeight;
  return {
    x: box.x * scaleX,
    y: box.y * scaleY,
    width: box.width * scaleX,
    height: box.height * scaleY,
  };
}

/**
 * Clamp a value between min and max.
 */
export function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

/**
 * Generate a UUID v4.
 */
export function generateId(): string {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
    const r = Math.random() * 16 | 0;
    const v = c === 'x' ? r : (r & 0x3 | 0x8);
    return v.toString(16);
  });
}

/**
 * Debounce a function.
 */
export function debounce<T extends (...args: unknown[]) => unknown>(
  func: T,
  wait: number,
): (...args: Parameters<T>) => void {
  let timeout: NodeJS.Timeout | null = null;
  return (...args: Parameters<T>) => {
    if (timeout) clearTimeout(timeout);
    timeout = setTimeout(() => func(...args), wait);
  };
}

/**
 * Throttle a function.
 */
export function throttle<T extends (...args: unknown[]) => unknown>(
  func: T,
  limit: number,
): (...args: Parameters<T>) => void {
  let inThrottle = false;
  return (...args: Parameters<T>) => {
    if (!inThrottle) {
      func(...args);
      inThrottle = true;
      setTimeout(() => (inThrottle = false), limit);
    }
  };
}
