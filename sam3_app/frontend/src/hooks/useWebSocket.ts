/**
 * WebSocket connection manager hook.
 */

import { useEffect, useRef, useCallback, useState } from 'react';
import type { WebSocketMessage } from '@/types';
import { useTrackingStore } from '@/stores/trackingStore';
import { useUIStore } from '@/stores/uiStore';

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';

interface UseWebSocketOptions {
  videoId: string | null;
  onMessage?: (message: WebSocketMessage) => void;
  onConnect?: () => void;
  onDisconnect?: () => void;
  onError?: (error: Event) => void;
}

export function useWebSocket({
  videoId,
  onMessage,
  onConnect,
  onDisconnect,
  onError,
}: UseWebSocketOptions) {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const [reconnectAttempts, setReconnectAttempts] = useState(0);

  const { addFrameData, updateTracksFromFrameData } = useTrackingStore();
  const { setProgress, setError, setMode } = useUIStore();

  // Connect to WebSocket
  const connect = useCallback(() => {
    if (!videoId || wsRef.current?.readyState === WebSocket.OPEN) return;

    const ws = new WebSocket(`${WS_URL}/ws/${videoId}`);

    ws.onopen = () => {
      setIsConnected(true);
      setReconnectAttempts(0);
      onConnect?.();
    };

    ws.onclose = () => {
      setIsConnected(false);
      onDisconnect?.();

      // Attempt reconnect with exponential backoff
      if (reconnectAttempts < 5) {
        const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), 30000);
        reconnectTimeoutRef.current = setTimeout(() => {
          setReconnectAttempts((prev) => prev + 1);
          connect();
        }, delay);
      }
    };

    ws.onerror = (error) => {
      onError?.(error);
    };

    ws.onmessage = (event) => {
      try {
        const message: WebSocketMessage = JSON.parse(event.data);
        handleMessage(message);
        onMessage?.(message);
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };

    wsRef.current = ws;
  }, [videoId, reconnectAttempts, onConnect, onDisconnect, onError, onMessage]);

  // Handle incoming messages
  const handleMessage = useCallback((message: WebSocketMessage) => {
    switch (message.type) {
      case 'tracking_frame':
        // Add frame data to store
        addFrameData(message.frame_index, message.detections.map(d => ({
          trackId: d.trackId,
          x: d.x,
          y: d.y,
          width: d.width,
          height: d.height,
          confidence: d.confidence,
        })));

        // Update progress
        setProgress({
          percent: Math.round((message.frame_index / message.total_frames) * 100),
          message: `Processing frame ${message.frame_index}/${message.total_frames}`,
          currentChunk: message.chunk_index,
          totalChunks: message.total_chunks,
          currentFrame: message.frame_index,
          totalFrames: message.total_frames,
        });
        break;

      case 'chunk_complete':
        setProgress({
          percent: Math.round((message.chunk_index + 1) / message.total_chunks * 100),
          message: `Chunk ${message.chunk_index + 1}/${message.total_chunks} complete`,
          currentChunk: message.chunk_index,
          totalChunks: message.total_chunks,
        });
        break;

      case 'tracking_complete':
        setProgress({
          percent: 100,
          message: 'Tracking complete',
          totalFrames: message.total_frames,
        });
        updateTracksFromFrameData();
        setMode('editing');
        break;

      case 'export_progress':
        setProgress({
          percent: message.percent,
          message: message.message,
        });
        break;

      case 'export_complete':
        setProgress({
          percent: 100,
          message: 'Export complete',
        });
        setMode('editing');
        break;

      case 'error':
        setError(message.message);
        setMode('editing');
        break;

      case 'pong':
        // Heartbeat response
        break;
    }
  }, [addFrameData, setProgress, updateTracksFromFrameData, setMode, setError]);

  // Disconnect
  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
    }
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setIsConnected(false);
  }, []);

  // Send message
  const send = useCallback((message: object) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(message));
    }
  }, []);

  // Start tracking
  const startTracking = useCallback((taskId: string) => {
    send({ type: 'start_tracking', task_id: taskId });
  }, [send]);

  // Cancel tracking
  const cancelTracking = useCallback((taskId: string) => {
    send({ type: 'cancel_tracking', task_id: taskId });
  }, [send]);

  // Ping for heartbeat
  const ping = useCallback(() => {
    send({ type: 'ping' });
  }, [send]);

  // Connect on mount or videoId change
  useEffect(() => {
    if (videoId) {
      connect();
    }

    return () => {
      disconnect();
    };
  }, [videoId, connect, disconnect]);

  // Heartbeat ping every 30 seconds
  useEffect(() => {
    if (!isConnected) return;

    const interval = setInterval(ping, 30000);
    return () => clearInterval(interval);
  }, [isConnected, ping]);

  return {
    isConnected,
    connect,
    disconnect,
    send,
    startTracking,
    cancelTracking,
  };
}
