'use client';

import { useState, useCallback, useRef } from 'react';
import { Download, Film, FileText } from 'lucide-react';
import { useVideoStore } from '@/stores/videoStore';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';
import { getExportCsvUrl, startVideoExport, getExportStatus, getExportVideoUrl } from '@/lib/api';

export function ExportPanel() {
  const [isExportingVideo, setIsExportingVideo] = useState(false);
  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const { metadata, startFrame, endFrame } = useVideoStore();
  const { frameData } = useTrackingStore();
  const { setMode, setError, setProgress } = useUIStore();

  const hasTrackingData = frameData.size > 0;

  // Export CSV
  const handleExportCsv = useCallback(() => {
    if (!metadata) return;
    window.open(getExportCsvUrl(metadata.videoId, startFrame, endFrame), '_blank');
  }, [metadata, startFrame, endFrame]);

  // Export Video with polling
  const handleExportVideo = useCallback(async () => {
    if (!metadata) return;

    try {
      setIsExportingVideo(true);
      setMode('exporting');
      setProgress({ percent: 0, message: 'Starting video export...' });

      const taskId = await startVideoExport(metadata.videoId, false, startFrame, endFrame);

      // Poll for completion
      pollIntervalRef.current = setInterval(async () => {
        try {
          const status = await getExportStatus(taskId);
          setProgress({
            percent: status.progress || 0,
            message: status.message || 'Exporting...',
          });

          if (status.status === 'completed') {
            if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
            setProgress({ percent: 100, message: 'Export complete' });
            setMode('editing');
            setIsExportingVideo(false);
            window.open(getExportVideoUrl(metadata.videoId), '_blank');
          } else if (status.status === 'error') {
            if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
            setError('Export failed');
            setMode('editing');
            setIsExportingVideo(false);
          }
        } catch {
          // Network error, keep trying
        }
      }, 2000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed');
      setMode('editing');
      setIsExportingVideo(false);
    }
  }, [metadata, startFrame, endFrame, setMode, setProgress, setError]);

  if (!hasTrackingData) {
    return null;
  }

  return (
    <div className="bg-gray-800 rounded-lg p-4">
      <h3 className="text-sm font-semibold text-gray-400 mb-3">
        Export <span className="font-normal text-gray-500">(frames {startFrame}–{endFrame})</span>
      </h3>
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
