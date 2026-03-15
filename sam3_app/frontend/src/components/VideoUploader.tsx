'use client';

import { useCallback, useState } from 'react';
import { Upload, Film } from 'lucide-react';
import { uploadVideo } from '@/lib/api';
import { useVideoStore } from '@/stores/videoStore';
import { useUIStore } from '@/stores/uiStore';

export function VideoUploader() {
  const [isDragging, setIsDragging] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadedBytes, setUploadedBytes] = useState(0);
  const [totalBytes, setTotalBytes] = useState(0);

  const { setMetadata } = useVideoStore();
  const { mode, setMode, setError } = useUIStore();

  const handleUpload = useCallback(async (file: File) => {
    if (!file.type.startsWith('video/')) {
      setError('Please upload a valid video file');
      return;
    }

    try {
      setMode('uploading');
      setUploadProgress(0);
      setUploadedBytes(0);
      setTotalBytes(file.size);

      // Upload to backend with progress tracking
      const metadata = await uploadVideo(file, ({ loaded, total, percent }) => {
        setUploadProgress(percent);
        setUploadedBytes(loaded);
        setTotalBytes(total);
      });

      setMetadata(metadata);
      setMode('editing');
      setUploadProgress(100);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Upload failed';
      if (message.includes('timeout')) {
        setError('Upload timed out. Try a smaller video or check your connection.');
      } else {
        setError(message);
      }
      setMode('idle');
    }
  }, [setMetadata, setMode, setError]);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    const file = e.dataTransfer.files[0];
    if (file) {
      handleUpload(file);
    }
  }, [handleUpload]);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  }, []);

  const handleFileSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      handleUpload(file);
    }
  }, [handleUpload]);

  if (mode === 'uploading') {
    const formatSize = (bytes: number) => {
      if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} GB`;
      if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} MB`;
      return `${(bytes / 1e3).toFixed(0)} KB`;
    };

    return (
      <div className="flex flex-col items-center justify-center p-8 border-2 border-dashed border-gray-600 rounded-lg bg-gray-800/50">
        <div className="w-12 h-12 border-4 border-teal-500 border-t-transparent rounded-full spinner mb-4" />
        <p className="text-lg">Uploading video...</p>
        <div className="w-64 h-2 bg-gray-700 rounded-full mt-4 overflow-hidden">
          <div
            className="h-full bg-teal-500 transition-all duration-300"
            style={{ width: `${uploadProgress}%` }}
          />
        </div>
        <p className="text-sm text-gray-400 mt-2">
          {uploadProgress}%
          {totalBytes > 0 && (
            <span> — {formatSize(uploadedBytes)} / {formatSize(totalBytes)}</span>
          )}
        </p>
      </div>
    );
  }

  return (
    <div
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      className={`
        flex flex-col items-center justify-center p-12
        border-2 border-dashed rounded-lg cursor-pointer
        transition-colors duration-200
        ${isDragging
          ? 'border-teal-500 bg-teal-500/10'
          : 'border-gray-600 bg-gray-800/50 hover:border-gray-500'
        }
      `}
    >
      <input
        type="file"
        accept="video/*"
        onChange={handleFileSelect}
        className="hidden"
        id="video-upload"
      />
      <label htmlFor="video-upload" className="cursor-pointer text-center">
        <div className="flex flex-col items-center">
          <div className="p-4 rounded-full bg-gray-700 mb-4">
            {isDragging ? (
              <Film className="w-12 h-12 text-teal-500" />
            ) : (
              <Upload className="w-12 h-12 text-gray-400" />
            )}
          </div>
          <p className="text-xl font-medium mb-2">
            {isDragging ? 'Drop video here' : 'Upload a video'}
          </p>
          <p className="text-gray-400">
            Drag and drop or click to select
          </p>
          <p className="text-gray-500 text-sm mt-2">
            Supports MP4, AVI, MOV, MKV (max 2GB)
          </p>
        </div>
      </label>
    </div>
  );
}
