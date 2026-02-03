'use client';

import { useUIStore } from '@/stores/uiStore';

export function ProgressBar() {
  const { progress, mode, error } = useUIStore();

  if (error) {
    return (
      <div className="bg-red-500/20 border border-red-500 rounded-lg p-4">
        <p className="text-red-400">{error}</p>
      </div>
    );
  }

  if (!progress && mode === 'idle') {
    return (
      <div className="bg-gray-800 rounded-lg p-4">
        <p className="text-gray-400">Ready</p>
      </div>
    );
  }

  if (!progress) return null;

  return (
    <div className="bg-gray-800 rounded-lg p-4">
      <div className="flex justify-between items-center mb-2">
        <span className="text-sm text-gray-300">{progress.message}</span>
        <span className="text-sm text-teal-400">{progress.percent}%</span>
      </div>
      <div className="w-full h-2 bg-gray-700 rounded-full overflow-hidden">
        <div
          className="h-full bg-teal-500 transition-all duration-300"
          style={{ width: `${progress.percent}%` }}
        />
      </div>
      {progress.currentChunk !== undefined && progress.totalChunks !== undefined && (
        <p className="text-xs text-gray-500 mt-2">
          Chunk {progress.currentChunk + 1} / {progress.totalChunks}
          {progress.currentFrame !== undefined && progress.totalFrames !== undefined && (
            <span> | Frame {progress.currentFrame} / {progress.totalFrames}</span>
          )}
        </p>
      )}
    </div>
  );
}
