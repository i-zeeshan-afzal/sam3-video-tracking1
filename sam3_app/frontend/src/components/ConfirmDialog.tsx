'use client';

import { X } from 'lucide-react';
import { useUIStore } from '@/stores/uiStore';

export function ConfirmDialog() {
  const { showConfirmDialog, confirmDialogProps, hideConfirm } = useUIStore();

  if (!showConfirmDialog || !confirmDialogProps) return null;

  const { title, message, onConfirm, onCancel } = confirmDialogProps;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="bg-gray-800 rounded-lg shadow-xl max-w-md w-full mx-4">
        <div className="flex justify-between items-center p-4 border-b border-gray-700">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button
            onClick={onCancel}
            className="p-1 rounded hover:bg-gray-700"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="p-4">
          <p className="text-gray-300">{message}</p>
        </div>
        <div className="flex justify-end gap-3 p-4 border-t border-gray-700">
          <button
            onClick={onCancel}
            className="px-4 py-2 rounded bg-gray-700 hover:bg-gray-600"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className="px-4 py-2 rounded bg-teal-600 hover:bg-teal-500"
          >
            Confirm
          </button>
        </div>
      </div>
    </div>
  );
}
