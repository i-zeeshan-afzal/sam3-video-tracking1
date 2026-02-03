'use client';

import { useState, useCallback } from 'react';
import { Download, Film, FileText } from 'lucide-react';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';
import { getExportCsvUrl, startVideoExport, getExportVideoUrl } from '@/lib/api';

export function ExportPanel() {
  const [isExportingVideo, setIsExportingVideo] = useState(false);

  const { metadata } = useVideoStore();
  const { frameData } = useTrackingStore();
  const { setMode, setError, setProgress } = useUIStore();

  const hasTrackingData = frameData.size > 0;

  // Export CSV
  const handleExportCsv = useCallback(() => {
    if (!metadata) return;

    // Open download link in new tab
    window.open(getExportCsvUrl(metadata.videoId), '_blank');
  }, [metadata]);

  // Export Video
  const handleExportVideo = useCallback(async () => {
    if (!metadata) return;

    try {
      setIsExportingVideo(true);
      setMode('exporting');
      setProgress({ percent: 0, message: 'Starting video export...' });

      await startVideoExport(metadata.videoId);

      // Progress will be updated via WebSocket
      // When complete, download will be triggered
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed');
      setMode('editing');
    } finally {
      setIsExportingVideo(false);
    }
  }, [metadata, setMode, setProgress, setError]);

  if (!hasTrackingData) {
    return null;
  }

  return (
    <div className="bg-gray-800 rounded-lg p-4">
      <h3 className="text-sm font-semibold text-gray-400 mb-3">Export</h3>
      <div className="flex gap-3">
        <button
          onClick={handleExportCsv}
          className="flex-1 px-4 py-2 bg-gray-700 hover:bg-gray-600 rounded flex items-center justify-center gap-2"
        >
          <FileText className="w-4 h-4" />
          Export CSV
        </button>
        <button
          onClick={handleExportVideo}
          disabled={isExportingVideo}
          className="flex-1 px-4 py-2 bg-gray-700 hover:bg-gray-600 rounded flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {isExportingVideo ? (
            <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full spinner" />
          ) : (
            <Film className="w-4 h-4" />
          )}
          Export Video
        </button>
      </div>
    </div>
  );
}
