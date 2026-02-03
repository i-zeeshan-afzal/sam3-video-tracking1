# SAM3 Video Tracker — Full-Stack Requirements

> **Purpose**: This document serves as the complete specification for building a local, single-session video object tracking application powered by Meta's SAM3 model. It is intended to be fed directly into Claude Code CLI for implementation.

---

## 1. Project Overview

A full-stack web application where a user uploads an MP4 video, draws/edits bounding boxes on frames, and runs SAM3-based object segmentation + tracking across the entire video using a chunked processing pipeline. The user can correct tracking mid-video, merge/fix track IDs, and export results as annotated video or CSV.

**Stack**: Next.js 14+ (App Router) frontend + FastAPI Python backend + WebSocket for real-time progress.

**Hardware**: Local machine with NVIDIA RTX 5080 Mobile (16 GB VRAM). Everything runs on `localhost`.

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────┐
│                   FRONTEND (Next.js)                │
│                                                     │
│  ┌───────────┐  ┌──────────┐  ┌──────────────────┐ │
│  │  Upload &  │  │ Canvas   │  │  Track Timeline  │ │
│  │  Controls  │  │ Overlay  │  │  & ID Manager    │ │
│  └───────────┘  └──────────┘  └──────────────────┘ │
│        │              │                │            │
│        └──────────────┼────────────────┘            │
│                       │ WebSocket + REST            │
└───────────────────────┼─────────────────────────────┘
                        │
┌───────────────────────┼─────────────────────────────┐
│                BACKEND (FastAPI)                     │
│                       │                             │
│  ┌────────────┐  ┌────┴─────┐  ┌─────────────────┐ │
│  │  Video     │  │ SAM3     │  │  Chunk Manager   │ │
│  │  Ingestion │  │ Predictor│  │  & ID Resolver   │ │
│  └────────────┘  └──────────┘  └─────────────────┘ │
│                                                     │
│  GPU: NVIDIA RTX 5080 Mobile (16 GB VRAM)          │
└─────────────────────────────────────────────────────┘
```

---

## 3. User Workflow (Step-by-Step)

```
1. User opens localhost:3000
2. User uploads an MP4 video
3. Backend extracts metadata (frame count, resolution, FPS)
4. Frontend displays the first frame with an editable Fabric.js canvas overlay
5. User OPTIONALLY enters a text prompt (e.g., "pig") → SAM3 auto-detects objects on first frame → bounding boxes appear on canvas
6. User can manually draw, resize, delete, or add more bounding boxes on the first frame
7. User clicks "Start Tracking"
8. Backend processes video in chunks:
   a. Extract chunk frames to temp directory
   b. Initialize SAM3 session with bounding boxes (and/or text prompt)
   c. Propagate tracking through chunk
   d. Stream per-frame results to frontend via WebSocket
   e. Match object IDs across chunk boundaries using IoU
   f. Clear GPU memory between chunks
9. Frontend displays real-time tracking playback (p5.js overlay for performance)
10. User can PAUSE at any frame:
    a. Fabric.js canvas activates with editable bounding boxes for that frame
    b. User adds/removes/adjusts boxes
    c. User clicks "Re-track" → backend re-processes from that frame forward (entire remaining video, re-chunked)
11. User reviews track timeline, fixes mismatched IDs via dropdown
12. User exports:
    a. CSV with detection data
    b. Annotated MP4 with bounding boxes overlay
13. Session ends. All temp data cleaned up.
```

---

## 4. Frontend Specification

### 4.1 Technology

| Concern | Technology |
|---------|-----------|
| Framework | Next.js 14+ (App Router, TypeScript) |
| Styling | Tailwind CSS |
| Paused/Edit overlay | Fabric.js (interactive canvas with editable bounding boxes) |
| Playing overlay | p5.js (high-performance rendering of bounding boxes during playback) |
| State management | Zustand (lightweight, works well with canvas libs) |
| Real-time comms | Native WebSocket client |
| HTTP requests | Axios or fetch |
| Icons | Lucide React |

### 4.2 Page Layout

Single-page application with three main regions:

```
┌──────────────────────────────────────────────────┐
│  HEADER BAR                                      │
│  [Upload Video] [Text Prompt Input] [Start/Stop] │
├──────────────────────────────────────────────────┤
│                                                  │
│              VIDEO VIEWPORT                      │
│   ┌──────────────────────────────────────────┐   │
│   │                                          │   │
│   │   <video> element (native HTML5)         │   │
│   │   + Canvas overlay (Fabric.js / p5.js)   │   │
│   │                                          │   │
│   └──────────────────────────────────────────┘   │
│                                                  │
│   [Play/Pause] [Step Back] [Step Forward]        │
│   [ Seek Slider ━━━━━━━━━●━━━━━━━━━━━━━━━ ]     │
│                                                  │
├──────────────────────────────────────────────────┤
│  TRACK TIMELINE PANEL                            │
│  ┌──────────────────────────────────────────┐    │
│  │ Track 0 (red)    ████████░░░████████  [▼]│    │
│  │ Track 1 (blue)   ░░████████████░░░░░  [▼]│    │
│  │ Track 2 (green)  ░░░░░░████████████░  [▼]│    │
│  └──────────────────────────────────────────┘    │
│  [Export CSV] [Export Video]                      │
├──────────────────────────────────────────────────┤
│  PROGRESS / STATUS BAR                           │
│  Processing chunk 3/12 ██████████░░░░ 67%        │
└──────────────────────────────────────────────────┘
```

### 4.3 Video Viewport & Canvas Overlay

#### Dual-Canvas Architecture

The system uses two canvas systems that swap based on playback state:

**When video is PAUSED (Fabric.js):**
- A Fabric.js canvas is positioned as an absolute overlay on top of the `<video>` element
- Existing tracked bounding boxes for the current frame are rendered as editable Fabric.js `Rect` objects
- Each box has:
  - Colored border matching its track ID color
  - Label showing `ID: {track_id}`
  - Drag handles for resizing
  - Ability to be selected and deleted (Delete/Backspace key)
- User can draw new boxes using a "draw box" tool (click + drag)
- Right-click context menu on a box: `Delete`, `Change ID`
- This is the ONLY mode where boxes are editable

**When video is PLAYING (p5.js):**
- Fabric.js canvas is hidden
- A p5.js sketch runs in a canvas overlaying the `<video>` element
- On each animation frame, p5.js reads the current video time, maps it to a frame index, and draws the corresponding bounding boxes from the tracking data store
- Boxes are drawn as simple colored rectangles with ID labels (non-interactive, display-only)
- p5.js `draw()` loop syncs with `requestAnimationFrame` for smooth rendering
- When user pauses, p5.js sketch pauses and Fabric.js canvas reactivates with editable boxes

#### Canvas ↔ Video Sync

- The `<video>` element is the source of truth for the current frame
- Frame index = `Math.floor(video.currentTime * fps)`
- Both canvas systems must match the video's `videoWidth` and `videoHeight` exactly, scaled to fit the viewport container via CSS while maintaining aspect ratio

### 4.4 Bounding Box Interaction (Fabric.js Details)

```typescript
interface BoundingBox {
  id: string;              // unique box ID (uuid)
  trackId: number;         // global track/object ID
  x: number;               // top-left x (pixels, relative to video resolution)
  y: number;               // top-left y
  width: number;           // box width
  height: number;          // box height
  frameIndex: number;      // which frame this box belongs to
  color: string;           // hex color assigned to trackId
  isUserDrawn: boolean;    // true if manually added by user
}
```

**Drawing new boxes:**
- User selects "Add Box" mode from toolbar
- Click and drag on Fabric.js canvas to create a new `Rect`
- On release, a new `BoundingBox` entry is created with the next available `trackId`
- The box immediately appears as an editable Fabric.js object

**Editing existing boxes:**
- Click to select → blue handles appear for resize
- Drag to move
- Delete key or toolbar button to remove
- All changes update the local bounding box store for that frame

### 4.5 Text Prompt Integration

- An input field in the header: `"Describe objects to detect (e.g., pig, car)..."`
- When user types a prompt and clicks "Detect":
  1. The current frame image is sent to the backend along with the text prompt
  2. Backend runs SAM3 `add_prompt` with `text=prompt` on that single frame
  3. Backend returns detected bounding boxes
  4. Frontend renders them as editable Fabric.js boxes on the canvas
- User can then manually refine (add/remove/resize) these detected boxes before starting full tracking

### 4.6 Playback Controls

| Control | Behavior |
|---------|----------|
| Play/Pause | Toggle video playback. On pause → switch to Fabric.js edit mode. On play → switch to p5.js display mode |
| Step Back (←) | Go to previous frame (`video.currentTime -= 1/fps`). Must be paused. |
| Step Forward (→) | Go to next frame (`video.currentTime += 1/fps`). Must be paused. |
| Seek Slider | Standard HTML range input synced to `video.currentTime`. Dragging pauses the video. |
| Keyboard: Space | Play/Pause toggle |
| Keyboard: Arrow Left/Right | Step frame back/forward (when paused) |

### 4.7 Track Timeline Panel

Located below the video viewport. Displays one horizontal bar per tracked object ID.

```
Track 0 ████████████░░░░░████████████  [▼ Fix ID]
Track 1 ░░░░████████████████░░░░░░░░░  [▼ Fix ID]
Track 2 ░░░░░░░░░░████████████████░░░  [▼ Fix ID]
─────────────────────────────────────────────────
        0s     5s     10s    15s    20s    25s
```

**Each track bar:**
- Colored segment where the object is detected (filled blocks)
- Empty/transparent where the object is NOT detected (gaps)
- Bar color matches the bounding box color for that track ID
- Clicking on a track bar segment seeks the video to that timestamp

**[▼ Fix ID] Dropdown per track:**
- Purpose: Fix mis-tracked objects. If SAM3 assigns a new ID to an object that was already tracked (e.g., after it re-appears), the user can merge/reassign.
- Dropdown options:
  - `"Keep as Track {N}"` (default, no change)
  - `"Merge into Track 0"`
  - `"Merge into Track 1"`
  - `"Merge into Track 2"`
  - ... (lists all other existing track IDs)
- When a merge is selected:
  - All detections from the source track get reassigned to the target track ID
  - The source track bar disappears
  - The target track bar extends to include the merged segments
  - The bounding box colors update accordingly
  - This change is applied retroactively to all stored frame data
  - A confirmation dialog: `"Merge Track 3 into Track 1? This will reassign all detections."`

### 4.8 Re-tracking from Mid-Video

When user pauses mid-video and edits bounding boxes, then clicks **"Re-track from here"**:

1. Frontend collects:
   - Current frame index
   - All bounding boxes on the current frame (user-edited set)
   - The text prompt (if any)
2. Sends to backend via REST: `POST /api/retrack`
3. Backend:
   - Discards all tracking data from `currentFrame` to end of video
   - Re-initializes SAM3 with the provided bounding boxes on `currentFrame`
   - Re-processes from `currentFrame` to end of video using the same chunking pipeline
   - Streams updated results via WebSocket
4. Frontend:
   - Clears tracking data from `currentFrame` onwards
   - Receives and stores new tracking data as it streams in
   - Progress bar shows re-tracking progress
5. Object IDs for frames BEFORE `currentFrame` are preserved unchanged

### 4.9 Export

**Export CSV Button:**
- Triggers `GET /api/export/csv`
- Backend generates CSV and returns as file download
- CSV columns: `frame_idx, track_id, x, y, width, height, confidence`
- Coordinates are in absolute pixels (not relative)

**Export Video Button:**
- Triggers `POST /api/export/video`
- Backend renders annotated video with bounding boxes burned in
- Uses OpenCV VideoWriter + ffmpeg re-encode
- Returns downloadable MP4
- Progress streamed via WebSocket

### 4.10 Progress & Status

- A status bar at the bottom of the page
- During tracking: `"Processing chunk 3/12 — Frame 1,245 / 6,000 — 21% complete"`
- During export: `"Rendering annotated video — 45% complete"`
- Idle: `"Ready"`
- Error states: Red text with error message and retry option

---

## 5. Backend Specification

### 5.1 Technology

| Concern | Technology |
|---------|-----------|
| Framework | FastAPI (Python 3.10+) |
| Model | SAM3 (`sam3` package, `build_sam3_video_predictor`) |
| Video Processing | OpenCV (`cv2`) |
| WebSocket | FastAPI WebSocket endpoints |
| Task Queue | In-process async (single user, single session) |
| GPU | PyTorch CUDA (NVIDIA RTX 5080 Mobile, 16 GB) |

### 5.2 API Endpoints

#### REST Endpoints

```
POST   /api/upload
       Body: multipart/form-data { video: File }
       Returns: { video_id, frame_count, width, height, fps, duration_seconds }
       Action: Save video to temp dir, extract metadata

GET    /api/frame/{video_id}/{frame_index}
       Returns: JPEG image of the requested frame
       Action: Seeks to frame, returns as image/jpeg

POST   /api/detect
       Body: { video_id, frame_index, text_prompt }
       Returns: { boxes: [{ track_id, x, y, width, height, confidence }] }
       Action: Run SAM3 text prompt detection on a single frame

POST   /api/track
       Body: {
         video_id,
         start_frame: 0,
         boxes: [{ track_id, x, y, width, height }],
         text_prompt: "pig" | null,
         chunk_size: 500
       }
       Returns: { task_id }
       Action: Starts async chunked tracking. Results streamed via WebSocket.

POST   /api/retrack
       Body: {
         video_id,
         start_frame: 1245,
         boxes: [{ track_id, x, y, width, height }],
         text_prompt: "pig" | null,
         chunk_size: 500
       }
       Returns: { task_id }
       Action: Re-tracks from given frame to end of video.
              Clears existing data from start_frame onwards.
              Results streamed via WebSocket.

GET    /api/export/csv/{video_id}
       Returns: CSV file download

POST   /api/export/video/{video_id}
       Body: { include_masks: false }
       Returns: { task_id }
       Action: Starts async video render. Progress via WebSocket. 
              On completion, sends download URL.

GET    /api/export/video/{video_id}/download
       Returns: MP4 file download

DELETE /api/session/{video_id}
       Action: Cleanup all temp files, free GPU memory
```

#### WebSocket Endpoint

```
WS     /ws/{video_id}
```

**Server → Client Messages:**

```jsonc
// Per-frame tracking result
{
  "type": "tracking_frame",
  "frame_index": 245,
  "total_frames": 6000,
  "chunk_index": 1,
  "total_chunks": 12,
  "detections": [
    {
      "track_id": 0,
      "x": 120,
      "y": 340,
      "width": 200,
      "height": 180,
      "confidence": 0.95
    }
  ]
}

// Chunk boundary notification
{
  "type": "chunk_complete",
  "chunk_index": 1,
  "total_chunks": 12,
  "objects_carried": 3
}

// Tracking complete
{
  "type": "tracking_complete",
  "total_frames": 6000,
  "total_detections": 45230,
  "unique_tracks": 5
}

// Export progress
{
  "type": "export_progress",
  "percent": 45,
  "message": "Rendering frame 2700/6000"
}

// Export complete
{
  "type": "export_complete",
  "export_type": "video",  // or "csv"
  "download_url": "/api/export/video/{video_id}/download"
}

// Error
{
  "type": "error",
  "message": "CUDA out of memory. Try reducing chunk_size."
}
```

### 5.3 SAM3 Integration (Chunked Processing Pipeline)

This is modeled after the reference Python script's approach but adapted for interactive use.

#### Core Pipeline

```python
# Pseudocode — the actual implementation should follow this flow

class SAM3Tracker:
    def __init__(self):
        self.predictor = build_sam3_video_predictor(gpus_to_use=[0])
        self.tracking_data: Dict[int, List[Detection]] = {}  # frame_idx -> detections
        self.global_id_counter = 0
    
    async def track_video(
        self,
        video_path: str,
        start_frame: int,
        boxes: List[BBox],         # user-drawn boxes
        text_prompt: Optional[str], # optional text prompt
        chunk_size: int = 500,
        iou_threshold: float = 0.3,
        websocket: WebSocket
    ):
        frame_reader = VideoFrameReader(video_path)
        total_frames = len(frame_reader)
        remaining_frames = total_frames - start_frame
        num_chunks = ceil(remaining_frames / chunk_size)
        
        prev_chunk_last_detections = []
        
        for chunk_idx in range(num_chunks):
            chunk_start = start_frame + (chunk_idx * chunk_size)
            chunk_end = min(chunk_start + chunk_size, total_frames)
            
            # 1. Extract chunk frames to temp JPEG directory
            temp_dir = extract_chunk_frames(video_path, chunk_start, chunk_end)
            
            # 2. Start SAM3 session
            response = self.predictor.handle_request({
                "type": "start_session",
                "resource_path": temp_dir
            })
            session_id = response["session_id"]
            
            # 3. Reset session
            self.predictor.handle_request({
                "type": "reset_session",
                "session_id": session_id
            })
            
            # 4. Add prompts on first frame of chunk
            if chunk_idx == 0:
                # First chunk: use user-provided boxes and/or text prompt
                if text_prompt:
                    self.predictor.handle_request({
                        "type": "add_prompt",
                        "session_id": session_id,
                        "frame_index": 0,
                        "text": text_prompt
                    })
                for box in boxes:
                    self.predictor.handle_request({
                        "type": "add_prompt",
                        "session_id": session_id,
                        "frame_index": 0,
                        "bbox": [box.x, box.y, box.x + box.w, box.y + box.h]
                    })
            else:
                # Subsequent chunks: re-detect with text prompt,
                # then match IDs to previous chunk using IoU
                if text_prompt:
                    response = self.predictor.handle_request({
                        "type": "add_prompt",
                        "session_id": session_id,
                        "frame_index": 0,
                        "text": text_prompt
                    })
                # Build ID mapping via IoU matching
                chunk_id_mapping = match_detections_across_chunks(
                    prev_chunk_last_detections,
                    response["outputs"],
                    iou_threshold
                )
            
            # 5. Propagate through chunk
            for frame_response in self.predictor.handle_stream_request({
                "type": "propagate_in_video",
                "session_id": session_id
            }):
                absolute_frame = chunk_start + frame_response["frame_index"]
                detections = parse_outputs(frame_response["outputs"], chunk_id_mapping)
                
                # Store tracking data
                self.tracking_data[absolute_frame] = detections
                
                # Stream to frontend via WebSocket
                await websocket.send_json({
                    "type": "tracking_frame",
                    "frame_index": absolute_frame,
                    "total_frames": total_frames,
                    "chunk_index": chunk_idx,
                    "total_chunks": num_chunks,
                    "detections": [d.to_dict() for d in detections]
                })
            
            # 6. Store last frame detections for cross-chunk matching
            prev_chunk_last_detections = self.tracking_data[chunk_end - 1]
            
            # 7. Close session, clear GPU memory
            self.predictor.handle_request({
                "type": "close_session",
                "session_id": session_id
            })
            gc.collect()
            torch.cuda.empty_cache()
            shutil.rmtree(temp_dir)
            
            await websocket.send_json({
                "type": "chunk_complete",
                "chunk_index": chunk_idx,
                "total_chunks": num_chunks
            })
```

#### Cross-Chunk ID Matching (IoU-Based)

Directly adapted from the reference script:

1. After processing chunk N, store the **last frame's detections** (bounding boxes + global IDs)
2. When starting chunk N+1, run SAM3 detection on the first frame
3. Compute IoU matrix between previous chunk's last-frame boxes and new chunk's first-frame boxes
4. Greedy matching: highest IoU pairs first, threshold ≥ 0.3
5. Matched objects keep their global ID
6. Unmatched new objects get the next available global ID
7. Unmatched old objects are considered "lost" (gap in their track)

### 5.4 Video Processing Utilities

```python
class VideoFrameReader:
    """Memory-efficient on-demand frame reader (same as reference script)."""
    
    def __init__(self, video_path: str):
        # Open with cv2.VideoCapture, extract metadata
        # Do NOT load all frames into memory
    
    def __getitem__(self, idx: int) -> np.ndarray:
        # Seek to frame idx, read single frame, return RGB numpy array
    
    def __len__(self) -> int:
        # Return total frame count


def extract_chunk_frames(video_path, start, end, temp_dir) -> str:
    """Extract frames [start, end) as numbered JPEGs to temp_dir.
    SAM3 requires a directory of JPEG frames, not an MP4 file."""


def render_annotated_video(
    video_path: str,
    tracking_data: Dict[int, List[Detection]],
    output_path: str,
    fps: float
):
    """Render final annotated video with bounding boxes burned in.
    Uses cv2.VideoWriter + ffmpeg re-encode for H.264 compatibility."""
```

### 5.5 File & Session Management

- All uploads stored in a temp directory: `/tmp/sam3tracker/{video_id}/`
- Structure:
  ```
  /tmp/sam3tracker/{video_id}/
  ├── original.mp4          # uploaded video
  ├── _temp_chunk_frames/   # temporary per-chunk JPEGs (cleaned after each chunk)
  ├── tracking_data.json    # accumulated tracking results
  └── export/
      ├── output.mp4        # rendered annotated video
      └── detections.csv    # exported CSV
  ```
- On `DELETE /api/session/{video_id}`: remove entire directory, free GPU memory
- Auto-cleanup: if no activity for 30 minutes, clean up session

---

## 6. Data Models

### 6.1 Shared Types (used by both frontend and backend)

```typescript
// Frontend TypeScript types — backend Python equivalents should mirror these

interface VideoMetadata {
  videoId: string;
  fileName: string;
  frameCount: number;
  width: number;
  height: number;
  fps: number;
  durationSeconds: number;
}

interface Detection {
  trackId: number;        // global object ID (consistent across chunks)
  x: number;              // top-left x in absolute pixels
  y: number;              // top-left y in absolute pixels
  width: number;          // box width in absolute pixels
  height: number;         // box height in absolute pixels
  confidence: number;     // 0.0 - 1.0
}

interface FrameData {
  frameIndex: number;
  detections: Detection[];
}

interface TrackInfo {
  trackId: number;
  color: string;          // hex color
  label: string;          // user-customizable label
  frameRanges: [number, number][];  // pairs of [startFrame, endFrame] where this track is active
  totalDetections: number;
}

interface TrackMergeRequest {
  sourceTrackId: number;
  targetTrackId: number;
}
```

---

## 7. Configuration & Defaults

```yaml
# Backend defaults (can be overridden via environment variables)
SAM3_CHUNK_SIZE: 500            # frames per chunk
SAM3_IOU_THRESHOLD: 0.3        # cross-chunk matching threshold
SAM3_MASK_ALPHA: 0.5           # mask overlay transparency for export
OUTPUT_FPS: 24                  # default output video FPS (overridden by source video FPS)
MAX_VIDEO_SIZE_MB: 2000         # max upload size (2 GB)
SESSION_TIMEOUT_MINUTES: 30     # auto-cleanup inactive sessions
TEMP_DIR: /tmp/sam3tracker      # base temp directory

# Frontend defaults
DEFAULT_CHUNK_SIZE: 500         # exposed in UI as advanced setting
BOX_LINE_WIDTH: 2               # bounding box stroke width
LABEL_FONT_SIZE: 14             # track ID label size
```

**Color palette for track IDs** (cycle through these):
```
Track 0:  #FF6B6B (red)
Track 1:  #4ECDC4 (teal)
Track 2:  #45B7D1 (blue)
Track 3:  #96CEB4 (green)
Track 4:  #FFEAA7 (yellow)
Track 5:  #DDA0DD (plum)
Track 6:  #98D8C8 (mint)
Track 7:  #F7DC6F (gold)
Track 8:  #BB8FCE (purple)
Track 9:  #F0B27A (orange)
... repeat with darker variants
```

---

## 8. Project File Structure

```
sam3-video-tracker/
├── README.md
├── docker-compose.yml          # optional: for containerized setup
│
├── frontend/
│   ├── package.json
│   ├── tsconfig.json
│   ├── tailwind.config.ts
│   ├── next.config.mjs
│   ├── public/
│   │   └── favicon.ico
│   └── src/
│       ├── app/
│       │   ├── layout.tsx
│       │   ├── page.tsx          # main single-page app
│       │   └── globals.css
│       ├── components/
│       │   ├── VideoUploader.tsx
│       │   ├── VideoPlayer.tsx       # <video> element + canvas management
│       │   ├── FabricCanvas.tsx      # Fabric.js edit overlay (paused state)
│       │   ├── P5Canvas.tsx          # p5.js playback overlay (playing state)
│       │   ├── PlaybackControls.tsx  # play/pause, step, seek
│       │   ├── ToolBar.tsx           # add box, text prompt, start tracking
│       │   ├── TrackTimeline.tsx     # horizontal track bars + ID fix dropdowns
│       │   ├── TrackBar.tsx          # individual track bar component
│       │   ├── ExportPanel.tsx       # CSV and Video export buttons
│       │   ├── ProgressBar.tsx       # chunk/frame progress display
│       │   └── ConfirmDialog.tsx     # reusable confirmation modal
│       ├── hooks/
│       │   ├── useWebSocket.ts       # WebSocket connection manager
│       │   ├── useVideoPlayer.ts     # video element control hook
│       │   └── useFabricCanvas.ts    # Fabric.js canvas lifecycle
│       ├── stores/
│       │   ├── videoStore.ts         # video metadata, playback state
│       │   ├── trackingStore.ts      # tracking data per frame, track info
│       │   └── uiStore.ts            # UI state (mode, progress, errors)
│       ├── lib/
│       │   ├── api.ts                # REST API client functions
│       │   ├── colors.ts             # track color palette
│       │   └── utils.ts              # coordinate conversion, etc.
│       └── types/
│           └── index.ts              # shared TypeScript interfaces
│
├── backend/
│   ├── requirements.txt
│   ├── main.py                      # FastAPI app entry point
│   ├── config.py                    # configuration / env vars
│   ├── routers/
│   │   ├── upload.py                # POST /api/upload
│   │   ├── frames.py                # GET /api/frame/{id}/{idx}
│   │   ├── tracking.py              # POST /api/track, /api/retrack, /api/detect
│   │   ├── export.py                # GET/POST /api/export/*
│   │   └── websocket.py             # WS /ws/{video_id}
│   ├── services/
│   │   ├── sam3_tracker.py          # SAM3 model wrapper + chunked pipeline
│   │   ├── video_reader.py          # VideoFrameReader class
│   │   ├── chunk_manager.py         # chunk extraction, cross-chunk ID matching
│   │   ├── id_resolver.py           # IoU matching, global ID assignment
│   │   └── export_service.py        # CSV generation, annotated video rendering
│   ├── models/
│   │   ├── schemas.py               # Pydantic request/response models
│   │   └── detection.py             # Detection, TrackInfo data classes
│   └── utils/
│       ├── video_utils.py           # frame extraction, ffmpeg helpers
│       └── cleanup.py               # session cleanup, temp file management
│
└── scripts/
    ├── start.sh                     # Launch both frontend and backend
    └── install.sh                   # Install all dependencies
```

---

## 9. Key Implementation Notes

### 9.1 Canvas Coordinate System

- All coordinates stored internally in **absolute video pixels** (e.g., 1920×1080)
- Fabric.js canvas is scaled to fit the viewport container but coordinates are mapped back to video resolution
- Conversion: `videoX = canvasX * (videoWidth / canvasDisplayWidth)`
- SAM3 expects coordinates in absolute pixels or relative (0-1); normalize as needed per the SAM3 API

### 9.2 Fabric.js ↔ p5.js Switching

```
User clicks PAUSE:
  1. Get current frame index from video.currentTime
  2. Look up tracking data for that frame
  3. Hide p5.js canvas
  4. Show Fabric.js canvas
  5. Render each detection as an editable Fabric.Rect
  6. Enable mouse interaction

User clicks PLAY:
  1. Serialize all Fabric.js box positions back to tracking store (in case user edited)
  2. Hide Fabric.js canvas
  3. Show p5.js canvas
  4. Resume video.play()
  5. p5.js draw() loop reads tracking data per frame
```

### 9.3 Performance Considerations

- **p5.js draw loop**: Only redraw when frame index changes (compare with previous frame). Drawing simple rectangles + text labels should be < 1ms per frame.
- **Tracking data storage**: Use a `Map<number, Detection[]>` (frame index → detections). For a 10-minute video at 30fps = 18,000 frames × ~5 detections = ~90K entries. This fits comfortably in browser memory as JSON (~10-20 MB).
- **WebSocket message rate**: Backend should batch or throttle to ~30 messages/second during tracking to avoid flooding the frontend.
- **Chunk frame extraction**: The bottleneck. For a 500-frame chunk at 1080p, extraction takes ~5-10 seconds. This is unavoidable since SAM3 requires JPEG directories.
- **GPU memory**: With 16 GB VRAM and chunk size 500, the model should stay within memory. If OOM occurs, reduce chunk_size automatically and retry.

### 9.4 Error Handling

| Error | Handling |
|-------|----------|
| CUDA OOM during tracking | Catch, halve chunk_size, retry from current chunk. Notify frontend via WebSocket. |
| Video upload fails | Return 400 with descriptive error. Frontend shows inline error. |
| SAM3 model not found | Return 503 on startup. Frontend shows "Model not loaded" banner. |
| WebSocket disconnect | Frontend auto-reconnects with exponential backoff (1s, 2s, 4s, max 30s). |
| Corrupt video file | Validate with OpenCV on upload. Return 422 if unreadable. |
| Frame extraction fails | Log error, skip frame, continue. Report gap to frontend. |

### 9.5 Re-tracking Behavior

When the user edits boxes mid-video and clicks "Re-track from here":

1. Backend receives `start_frame` and updated `boxes`
2. **All tracking data from `start_frame` to end of video is discarded**
3. Backend re-chunks: `remaining = total_frames - start_frame`, `num_new_chunks = ceil(remaining / chunk_size)`
4. First new chunk starts at `start_frame` with user-provided boxes as prompts
5. Subsequent chunks use IoU matching as normal
6. Frontend progressively replaces old tracking data with new data as it streams in
7. Track IDs from frames BEFORE `start_frame` are preserved; the re-tracking uses the same global ID counter

---

## 10. Dependencies

### Frontend
Next.js 14+ (App Router), React 18, Fabric.js, p5.js, Zustand, Axios, Lucide React, Tailwind CSS, TypeScript.

### Backend
FastAPI, Uvicorn, python-multipart, websockets, OpenCV (headless), NumPy, PyTorch (CUDA), torchvision, sam3 (SAM3 model package), Pillow, tqdm, Pydantic.

---

## 11. Startup & Run Instructions

```bash
# Terminal 1: Backend
cd backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2: Frontend
cd frontend
npm install
npm run dev
# Opens at http://localhost:3000

# Or use the convenience script:
./scripts/start.sh
```

### Environment Variables

```bash
# Backend (.env)
SAM3_CHUNK_SIZE=500
SAM3_IOU_THRESHOLD=0.3
CUDA_VISIBLE_DEVICES=0
TEMP_DIR=/tmp/sam3tracker

# Frontend (.env.local)
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

---

## 12. Acceptance Criteria

The application is complete when:

1. **Upload**: User can upload an MP4 video of any resolution and see the first frame displayed
2. **Text Detection**: User can enter a text prompt, and SAM3 auto-detects matching objects with bounding boxes displayed on canvas
3. **Manual Box Drawing**: User can draw, resize, move, and delete bounding boxes on any paused frame using Fabric.js
4. **Combined Prompting**: User can use both text prompt AND manual boxes together before tracking
5. **Chunked Tracking**: Video is processed in configurable chunks (default 500 frames) without OOM errors
6. **Real-time Progress**: WebSocket streams per-frame results; progress bar shows chunk/frame progress
7. **Playback Overlay**: During playback, p5.js smoothly renders bounding boxes synced to video frames
8. **Pause & Edit**: Pausing switches to Fabric.js with editable boxes for the current frame
9. **Re-track**: Editing boxes mid-video and clicking "Re-track" re-processes from that frame forward
10. **Track Timeline**: Each tracked object has a colored bar showing its presence across the video
11. **ID Fix**: Dropdown on each track allows merging/reassigning mismatched track IDs
12. **Export CSV**: Downloads a CSV with columns: `frame_idx, track_id, x, y, width, height, confidence`
13. **Export Video**: Renders and downloads an annotated MP4 with bounding boxes burned in
14. **Cross-chunk Continuity**: Object IDs are consistent across chunk boundaries via IoU matching
15. **Cleanup**: Session data is cleaned up on explicit delete or after 30 minutes of inactivity
