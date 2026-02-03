#!/bin/bash

# SAM3 Video Tracker - Installation Script

echo "Installing SAM3 Video Tracker dependencies..."

# Check if running in the right directory
if [ ! -d "backend" ] || [ ! -d "frontend" ]; then
    echo "Error: Please run this script from the sam3_app directory"
    exit 1
fi

# Install backend dependencies
echo ""
echo "Installing backend dependencies..."
echo "Note: Make sure your conda environment with SAM3 is activated"
cd backend
pip install -r requirements.txt

# Check CUDA
python -c "import torch; print(f'CUDA available: {torch.cuda.is_available()}')"
if python -c "import torch; exit(0 if torch.cuda.is_available() else 1)"; then
    python -c "import torch; print(f'GPU: {torch.cuda.get_device_name(0)}')"
else
    echo "Warning: CUDA is not available. SAM3 will run on CPU (slower)."
fi
cd ..

# Install frontend dependencies
echo ""
echo "Installing frontend dependencies..."
cd frontend
npm install
cd ..

echo ""
echo "=========================================="
echo "Installation complete!"
echo "=========================================="
echo "Activate your conda environment, then run:"
echo "  ./scripts/start.sh"
echo "=========================================="
