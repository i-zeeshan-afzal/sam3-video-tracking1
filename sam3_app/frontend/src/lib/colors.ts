/**
 * Track color palette and utilities.
 */

export const TRACK_COLORS = [
  '#FF6B6B',  // red (Track 0)
  '#4ECDC4',  // teal (Track 1)
  '#45B7D1',  // blue (Track 2)
  '#96CEB4',  // green (Track 3)
  '#FFEAA7',  // yellow (Track 4)
  '#DDA0DD',  // plum (Track 5)
  '#98D8C8',  // mint (Track 6)
  '#F7DC6F',  // gold (Track 7)
  '#BB8FCE',  // purple (Track 8)
  '#F0B27A',  // orange (Track 9)
];

/**
 * Get color for a track ID (cycles through palette).
 */
export function getTrackColor(trackId: number): string {
  return TRACK_COLORS[trackId % TRACK_COLORS.length];
}

/**
 * Convert hex color to RGB array.
 */
export function hexToRgb(hex: string): [number, number, number] {
  const result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
  if (result) {
    return [
      parseInt(result[1], 16),
      parseInt(result[2], 16),
      parseInt(result[3], 16),
    ];
  }
  return [255, 107, 107];  // Default red
}

/**
 * Convert hex color to RGBA string.
 */
export function hexToRgba(hex: string, alpha: number = 1): string {
  const [r, g, b] = hexToRgb(hex);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/**
 * Get contrasting text color (black or white) for a background.
 */
export function getContrastColor(hex: string): string {
  const [r, g, b] = hexToRgb(hex);
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.5 ? '#000000' : '#FFFFFF';
}
