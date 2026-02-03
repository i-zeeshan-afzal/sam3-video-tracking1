/**
 * UI state store.
 */

import { create } from 'zustand';
import type { AppMode, ProgressInfo } from '@/types';

interface UIState {
  // App mode
  mode: AppMode;

  // Progress
  progress: ProgressInfo | null;

  // Error state
  error: string | null;

  // Tool selection
  selectedTool: 'select' | 'draw';

  // Dialogs
  showConfirmDialog: boolean;
  confirmDialogProps: {
    title: string;
    message: string;
    onConfirm: () => void;
    onCancel: () => void;
  } | null;

  // Actions
  setMode: (mode: AppMode) => void;
  setProgress: (progress: ProgressInfo | null) => void;
  updateProgress: (updates: Partial<ProgressInfo>) => void;
  setError: (error: string | null) => void;
  setSelectedTool: (tool: 'select' | 'draw') => void;

  showConfirm: (title: string, message: string) => Promise<boolean>;
  hideConfirm: () => void;

  reset: () => void;
}

let resolveConfirm: ((value: boolean) => void) | null = null;

export const useUIStore = create<UIState>((set, get) => ({
  // Initial state
  mode: 'idle',
  progress: null,
  error: null,
  selectedTool: 'select',
  showConfirmDialog: false,
  confirmDialogProps: null,

  // Actions
  setMode: (mode) => set({ mode }),

  setProgress: (progress) => set({ progress }),

  updateProgress: (updates) => {
    const { progress } = get();
    if (progress) {
      set({ progress: { ...progress, ...updates } });
    } else {
      set({ progress: updates as ProgressInfo });
    }
  },

  setError: (error) => set({ error }),

  setSelectedTool: (tool) => set({ selectedTool: tool }),

  showConfirm: (title, message) => {
    return new Promise((resolve) => {
      resolveConfirm = resolve;
      set({
        showConfirmDialog: true,
        confirmDialogProps: {
          title,
          message,
          onConfirm: () => {
            if (resolveConfirm) resolveConfirm(true);
            set({ showConfirmDialog: false, confirmDialogProps: null });
          },
          onCancel: () => {
            if (resolveConfirm) resolveConfirm(false);
            set({ showConfirmDialog: false, confirmDialogProps: null });
          },
        },
      });
    });
  },

  hideConfirm: () => {
    if (resolveConfirm) resolveConfirm(false);
    set({ showConfirmDialog: false, confirmDialogProps: null });
  },

  reset: () => set({
    mode: 'idle',
    progress: null,
    error: null,
    selectedTool: 'select',
    showConfirmDialog: false,
    confirmDialogProps: null,
  }),
}));
