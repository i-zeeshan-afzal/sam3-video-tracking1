# SAM3 Video Tracker - Docker Setup

This guide explains how to run the SAM3 Video Tracker using Docker containers.

## Prerequisites

### 1. Docker & Docker Compose

**Windows:**
- Install [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- Enable WSL2 backend in Docker Desktop settings

**Linux/WSL2:**
```bash
# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Add your user to docker group
sudo usermod -aG docker $USER
newgrp docker
```

### 2. NVIDIA Container Toolkit (Required for GPU)

The backend requires GPU access for SAM3. Install NVIDIA Container Toolkit:

**Ubuntu/WSL2:**
```bash
# Add NVIDIA repository
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -s -L https://nvidia.github.io/nvidia-docker/gpgkey | sudo apt-key add -
curl -s -L https://nvidia.github.io/nvidia-docker/$distribution/nvidia-docker.list | sudo tee /etc/apt/sources.list.d/nvidia-docker.list

# Install toolkit
sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit

# Restart Docker
sudo systemctl restart docker
```

**Verify GPU access:**
```bash
docker run --rm --gpus all nvidia/cuda:12.1-base-ubuntu22.04 nvidia-smi
```

You should see your GPU info displayed.

---

## Quick Start

### Production Mode

```bash
cd sam3_app
docker-compose up --build
```

### Development Mode (Hot Reload)

```bash
cd sam3_app
docker-compose -f docker-compose.dev.yml up --build
```

**Access the application:**
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs

---

## SAM3 Package Installation

The SAM3 package needs to be available inside the Docker container. Choose one of these methods:

### Method 1: Mount from Host (Recommended for Development)

The `docker-compose.yml` already mounts the parent directory. Update the PYTHONPATH:

```yaml
# In docker-compose.yml, under backend service:
environment:
  - PYTHONPATH=/workspace
volumes:
  - ../:/workspace:ro  # Mounts parent directory containing SAM3
```

### Method 2: Install in Dockerfile

Edit `backend/Dockerfile` and add SAM3 installation:

```dockerfile
# If SAM3 is available on PyPI:
RUN pip install sam3

# Or install from GitHub:
RUN pip install git+https://github.com/your-org/sam3.git

# Or copy from local directory (add to docker-compose volumes first):
COPY sam3 /app/sam3
ENV PYTHONPATH="${PYTHONPATH}:/app"
```

### Method 3: Custom Base Image

Create a base image with SAM3 pre-installed:

```dockerfile
# Dockerfile.base
FROM nvidia/cuda:12.1-cudnn8-runtime-ubuntu22.04

# Install SAM3 and dependencies
RUN pip install sam3 torch torchvision

# Save as base image
# docker build -f Dockerfile.base -t sam3-base:latest .
```

Then use it in `backend/Dockerfile`:
```dockerfile
FROM sam3-base:latest
# ... rest of Dockerfile
```

---

## Configuration

### Environment Variables

**Backend (`docker-compose.yml`):**

| Variable | Default | Description |
|----------|---------|-------------|
| `CUDA_VISIBLE_DEVICES` | `0` | GPU device ID |
| `SAM3_CHUNK_SIZE` | `500` | Frames per processing chunk |
| `SAM3_IOU_THRESHOLD` | `0.3` | IoU threshold for ID matching |
| `TEMP_DIR` | `/tmp/sam3tracker` | Temporary file directory |

**Frontend (build args):**

| Variable | Default | Description |
|----------|---------|-------------|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend API URL |
| `NEXT_PUBLIC_WS_URL` | `ws://localhost:8000` | WebSocket URL |

### Customizing URLs

If running on a different host or port, update `docker-compose.yml`:

```yaml
frontend:
  build:
    args:
      - NEXT_PUBLIC_API_URL=http://your-server:8000
      - NEXT_PUBLIC_WS_URL=ws://your-server:8000
```

---

## Docker Commands

### Build

```bash
# Build all services
docker-compose build

# Build specific service
docker-compose build backend
docker-compose build frontend

# Build without cache
docker-compose build --no-cache
```

### Run

```bash
# Start all services
docker-compose up

# Start in detached mode (background)
docker-compose up -d

# Start specific service
docker-compose up backend
```

### Stop

```bash
# Stop all services
docker-compose down

# Stop and remove volumes
docker-compose down -v

# Stop and remove images
docker-compose down --rmi all
```

### Logs

```bash
# View all logs
docker-compose logs

# Follow logs
docker-compose logs -f

# View specific service logs
docker-compose logs backend
docker-compose logs frontend
```

### Shell Access

```bash
# Access backend container
docker-compose exec backend bash

# Access frontend container
docker-compose exec frontend sh

# Run one-off command
docker-compose exec backend python -c "import torch; print(torch.cuda.is_available())"
```

---

## Troubleshooting

### GPU Not Detected

```bash
# Check if NVIDIA runtime is available
docker info | grep -i nvidia

# Test GPU access
docker run --rm --gpus all nvidia/cuda:12.1-base-ubuntu22.04 nvidia-smi

# If using Docker Desktop, ensure "Use WSL 2 based engine" is enabled
```

### Port Already in Use

```bash
# Find what's using the port
sudo lsof -i :8000
sudo lsof -i :3000

# Or change ports in docker-compose.yml
ports:
  - "8001:8000"  # Maps host 8001 to container 8000
```

### Container Keeps Restarting

```bash
# Check logs for errors
docker-compose logs backend

# Common issues:
# - SAM3 not found: Check PYTHONPATH and volume mounts
# - CUDA error: Verify nvidia-container-toolkit installation
# - Out of memory: Reduce SAM3_CHUNK_SIZE
```

### WebSocket Connection Failed

If the frontend can't connect to the WebSocket:

1. Ensure backend is healthy:
   ```bash
   curl http://localhost:8000/health
   ```

2. Check CORS settings in `backend/main.py`

3. Verify WebSocket URL in frontend environment

### Build Failures

```bash
# Clear Docker cache
docker builder prune

# Remove all unused images
docker image prune -a

# Rebuild from scratch
docker-compose build --no-cache
```

---

## Resource Management

### Memory Limits

Add memory limits to prevent OOM:

```yaml
# docker-compose.yml
backend:
  deploy:
    resources:
      limits:
        memory: 16G
      reservations:
        memory: 8G
        devices:
          - driver: nvidia
            count: 1
            capabilities: [gpu]
```

### Temp File Cleanup

The backend stores temporary files in a Docker volume. To clean up:

```bash
# Remove the volume
docker-compose down -v

# Or manually clean inside container
docker-compose exec backend rm -rf /tmp/sam3tracker/*
```

---

## Production Deployment

For production, consider:

1. **Use specific image tags** instead of `latest`
2. **Add health checks** (already configured)
3. **Use secrets** for sensitive environment variables
4. **Set up logging** to external service
5. **Use reverse proxy** (nginx/traefik) for HTTPS

Example with Traefik:

```yaml
# docker-compose.prod.yml
services:
  traefik:
    image: traefik:v2.10
    command:
      - "--providers.docker=true"
      - "--entrypoints.web.address=:80"
      - "--entrypoints.websecure.address=:443"
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock

  frontend:
    labels:
      - "traefik.http.routers.frontend.rule=Host(`tracker.yourdomain.com`)"
```

---

## File Structure

```
sam3_app/
├── docker-compose.yml        # Production configuration
├── docker-compose.dev.yml    # Development with hot reload
├── DOCKER.md                 # This file
│
├── backend/
│   ├── Dockerfile            # Backend image (NVIDIA CUDA)
│   ├── .dockerignore         # Files to exclude from build
│   └── ...
│
└── frontend/
    ├── Dockerfile            # Production image (multi-stage)
    ├── Dockerfile.dev        # Development image
    ├── .dockerignore         # Files to exclude from build
    └── ...
```
