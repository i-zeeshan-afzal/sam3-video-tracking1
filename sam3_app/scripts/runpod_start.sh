#!/bin/bash
# =============================================================================
# RunPod Pod Startup Script for SAM3 Video Tracker Backend
# =============================================================================
#
# This script sets up and runs the backend on a RunPod GPU pod.
#
# Usage (on RunPod pod):
#   1. Clone the repo:  git clone <repo-url> /workspace/sam3-video-tracking1
#   2. Run this script: bash /workspace/sam3-video-tracking1/sam3_app/scripts/runpod_start.sh
#
# Or set as the pod's Docker CMD / start script.
# =============================================================================

set -e

REPO_DIR="/workspace/sam3-video-tracking1"
BACKEND_DIR="$REPO_DIR/sam3_app/backend"

echo "============================================="
echo "  SAM3 Video Tracker - RunPod Setup"
echo "============================================="

# ---- Check GPU ----
echo ""
echo "[1/5] Checking GPU..."
if command -v nvidia-smi &> /dev/null; then
    nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
else
    echo "WARNING: nvidia-smi not found. GPU may not be available."
fi

python -c "import torch; print(f'PyTorch CUDA: {torch.cuda.is_available()}, GPU: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else \"N/A\"}')" 2>/dev/null || true

# ---- Install SAM3 package ----
echo ""
echo "[2/5] Installing SAM3 package..."
if [ -f "$REPO_DIR/pyproject.toml" ]; then
    pip install -e "$REPO_DIR" --quiet
    echo "SAM3 package installed."
else
    echo "ERROR: pyproject.toml not found at $REPO_DIR"
    echo "Make sure the repo is cloned to $REPO_DIR"
    exit 1
fi

# ---- Install backend dependencies ----
echo ""
echo "[3/5] Installing backend dependencies..."
pip install -r "$BACKEND_DIR/requirements.txt" --quiet
echo "Backend dependencies installed."

# ---- Configure environment ----
echo ""
echo "[4/5] Configuring environment..."
export CORS_ORIGINS="*"
export TEMP_DIR="/tmp/sam3tracker"
export SAM3_CHUNK_SIZE="${SAM3_CHUNK_SIZE:-500}"
export SAM3_IOU_THRESHOLD="${SAM3_IOU_THRESHOLD:-0.3}"
mkdir -p "$TEMP_DIR"

echo "  CORS_ORIGINS=$CORS_ORIGINS"
echo "  TEMP_DIR=$TEMP_DIR"
echo "  SAM3_CHUNK_SIZE=$SAM3_CHUNK_SIZE"

# ---- Start server ----
echo ""
echo "[5/5] Starting FastAPI server on port 8000..."
echo ""
echo "============================================="
echo "  Backend is starting!"
echo ""
echo "  Your RunPod proxy URL will be:"
echo "  https://<POD_ID>-8000.proxy.runpod.net"
echo ""
echo "  Set this in your local frontend .env.local:"
echo "  NEXT_PUBLIC_API_URL=https://<POD_ID>-8000.proxy.runpod.net"
echo "============================================="
echo ""

cd "$BACKEND_DIR"
exec uvicorn main:app --host 0.0.0.0 --port 8000
