# SAM3 Video Tracker

A full-stack web application for video object tracking powered by Meta's SAM3 model.

## Features

- Upload MP4 videos for processing
- Draw/edit bounding boxes on frames using Fabric.js
- Text prompt-based object detection
- Chunked video processing for long videos
- Real-time tracking progress via WebSocket
- Cross-chunk ID consistency using IoU matching
- Track timeline with ID merge capability
- Export tracking data as CSV
- Export annotated video with bounding boxes

## Requirements

- Python 3.10+ (with conda environment containing SAM3)
- Node.js 18+
- NVIDIA GPU with CUDA (RTX 5080 Mobile recommended)
- SAM3 model package installed in conda environment

## Installation

### Backend

Activate your existing conda environment with SAM3 installed, then install additional dependencies:

```bash
cd backend
pip install -r requirements.txt
```

### Frontend

```bash
cd frontend
npm install
```

## Running

### Option 1: Docker (Recommended)

```bash
cd sam3_app

# Production
docker-compose up --build

# Development (hot reload)
docker-compose -f docker-compose.dev.yml up --build
```

Open http://localhost:3000 in your browser.

> **See [DOCKER.md](DOCKER.md) for detailed Docker instructions**, including:
> - NVIDIA Container Toolkit setup
> - SAM3 installation in containers
> - Troubleshooting
> - Production deployment

### Option 2: Manual Setup

**Terminal 1 (Backend):**
```bash
cd sam3_app/backend
conda activate your_sam3_env
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 (Frontend):**
```bash
cd sam3_app/frontend
npm install
npm run dev
```

Open http://localhost:3000 in your browser.

## Usage

1. **Upload Video**: Drag and drop or click to upload an MP4 video
2. **Detect Objects**: Enter a text prompt (e.g., "pig") and click "Detect"
3. **Draw Boxes**: Use the draw tool to manually add bounding boxes
4. **Start Tracking**: Click "Start Tracking" to process the video
5. **Review & Edit**: Pause playback to edit boxes, click "Re-track from here" to re-process
6. **Fix Track IDs**: Use the timeline dropdowns to merge mismatched tracks
7. **Export**: Download CSV or annotated video

## API Endpoints

### REST

- `POST /api/upload` - Upload video
- `GET /api/frame/{video_id}/{frame_index}` - Get frame image
- `POST /api/detect` - Detect objects using text prompt
- `POST /api/track` - Start tracking
- `POST /api/retrack` - Re-track from frame
- `GET /api/export/csv/{video_id}` - Export CSV
- `POST /api/export/video/{video_id}` - Export annotated video
- `DELETE /api/session/{video_id}` - Delete session

### WebSocket

- `WS /ws/{video_id}` - Real-time tracking progress

## Configuration

### Backend (.env)

```env
SAM3_CHUNK_SIZE=500
SAM3_IOU_THRESHOLD=0.3
CUDA_VISIBLE_DEVICES=0
TEMP_DIR=/tmp/sam3tracker
```

### Frontend (.env.local)

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

## Project Structure

```
sam3_app/
├── docker-compose.yml       # Production Docker config
├── docker-compose.dev.yml   # Development Docker config
│
├── backend/
│   ├── Dockerfile           # Backend container
│   ├── main.py              # FastAPI entry point
│   ├── config.py            # Configuration
│   ├── requirements.txt     # Python dependencies
│   ├── routers/             # API endpoints
│   ├── services/            # Business logic
│   ├── models/              # Data models
│   └── utils/               # Utilities
│
├── frontend/
│   ├── Dockerfile           # Production frontend container
│   ├── Dockerfile.dev       # Development frontend container
│   ├── src/
│   │   ├── app/             # Next.js pages
│   │   ├── components/      # React components
│   │   ├── hooks/           # Custom hooks
│   │   ├── stores/          # Zustand stores
│   │   ├── lib/             # Utilities
│   │   └── types/           # TypeScript types
│   └── public/
│
└── scripts/
    ├── start.sh             # Linux/Mac startup
    ├── start.bat            # Windows startup
    └── install.sh           # Installation script
```

## Tech Stack

### Frontend
- Next.js 14+ (App Router)
- React 18
- TypeScript
- Tailwind CSS
- Fabric.js (editing)
- p5.js (playback)
- Zustand (state)
- Axios (HTTP)
- Lucide React (icons)

### Backend
- FastAPI
- Python 3.10+
- PyTorch (CUDA)
- OpenCV
- SAM3 model
- WebSockets
- Pydantic

## License

MIT
