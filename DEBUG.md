# SAM3 Video Tracking — Services & Operations Guide

## Services Overview

| Service | Description | Port |
|---------|-------------|------|
| `sam3-video-tracking` | FastAPI backend (uvicorn, conda env: sam3) | 8000 |
| `sam3-video-tracking-frontend` | Next.js frontend (pnpm dev, node v25.8.1) | 3000 |
| `ngrok-backend` | Ngrok tunnel → `sam3-app.ngrok.app` | — |
| `ngrok-frontend` | Ngrok tunnel → `object-tracker.ngrok.app` | — |

All services are enabled to **start automatically on boot** and **restart on crash**.

---

## Service File Locations

```
/etc/systemd/system/sam3-video-tracking.service
/etc/systemd/system/sam3-video-tracking-frontend.service
/etc/systemd/system/ngrok-backend.service
/etc/systemd/system/ngrok-frontend.service
```

---

## Access URLs

| URL | Description |
|-----|-------------|
| `http://100.85.214.98:3000` | Frontend via Tailscale (LAN only) |
| `http://100.85.214.98:8000` | Backend API via Tailscale (LAN only) |
| `https://object-tracker.ngrok.app` | Frontend via ngrok (public) |
| `https://sam3-app.ngrok.app` | Backend API via ngrok (public) |
| `http://localhost:8000/docs` | Swagger API docs (local only) |
| `http://localhost:8000/health` | Health check (local only) |

---

## Essential Commands

### Start / Stop / Restart
```bash
sudo systemctl start   <service-name>
sudo systemctl stop    <service-name>
sudo systemctl restart <service-name>
```

### Restart all services at once (e.g. after code update)
```bash
sudo systemctl restart sam3-video-tracking sam3-video-tracking-frontend ngrok-backend ngrok-frontend
```

### Check status
```bash
sudo systemctl status sam3-video-tracking
sudo systemctl status sam3-video-tracking-frontend
sudo systemctl status ngrok-backend
sudo systemctl status ngrok-frontend
```

### View logs
```bash
# Live tail
journalctl -u sam3-video-tracking -f

# Last 50 lines
journalctl -u sam3-video-tracking -n 50 --no-pager

# Frontend logs
journalctl -u sam3-video-tracking-frontend -f
```

### Enable / Disable auto-start on boot
```bash
sudo systemctl enable  <service-name>
sudo systemctl disable <service-name>
```

### Reload after editing a service file
```bash
sudo systemctl daemon-reload
sudo systemctl restart <service-name>
```

> ⚠️ Always run `daemon-reload` after editing any `.service` file or changes won't take effect.

---

## Environment & Paths

| Item | Path |
|------|------|
| Conda env | `/home/zeeshan/anaconda3/envs/sam3` |
| Uvicorn binary | `/home/zeeshan/anaconda3/envs/sam3/bin/uvicorn` |
| Node binary | `/home/zeeshan/.nvm/versions/node/v25.8.1/bin/node` |
| Pnpm binary | `/home/zeeshan/.nvm/versions/node/v25.8.1/bin/pnpm` |
| Ngrok binary | `/usr/local/bin/ngrok` |
| Backend dir | `/home/zeeshan/projects/sam3-video-tracking1/sam3_app/backend` |
| Frontend dir | `/home/zeeshan/projects/sam3-video-tracking1/sam3_app/frontend` |
| Frontend env | `/home/zeeshan/projects/sam3-video-tracking1/sam3_app/frontend/.env.local` |

---

## Troubleshooting

### Quick Reference

| Exit Code | Cause | Fix |
|-----------|-------|-----|
| `200/CHDIR` | `WorkingDirectory` path wrong | Fix path in service file |
| `203/EXEC` | Binary not found at `ExecStart` path | Use full absolute path |
| `217/USER` | `User=` in service file doesn't exist | Check with `whoami` |
| `Errno 98` | Port already in use | Kill process on that port |
| `status=1/FAILURE` | App crashed at runtime | Check logs with `journalctl` |
| `ERR_NGROK_108` | Ngrok auth token missing/expired | Re-add auth token |

---

### Port Already in Use

**Symptom:** `ERROR: [Errno 98] Address already in use` in logs.

Happens when a process (e.g. manually started uvicorn) is still running on the port.

```bash
# Find what's using port 8000
sudo lsof -i :8000

# Kill it
sudo kill -9 $(sudo lsof -t -i :8000)

# Restart the service
sudo systemctl restart sam3-video-tracking
```

> ✅ Always use `systemctl` to start/stop — never run `uvicorn` or `pnpm dev` manually in a terminal, as orphan processes will block the port.

---

### CORS Errors

**Symptom:** Browser console shows `Access-Control-Allow-Origin` error.

Open `sam3_app/backend/main.py` and add the missing origin:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://host.docker.internal:3000",
        "http://100.85.214.98:3000",           # Tailscale
        "https://sam3-app.ngrok.app",           # Ngrok backend
        "https://object-tracker.ngrok.app",     # Ngrok frontend
    ],
    ...
)
```

Then restart the backend:
```bash
sudo systemctl restart sam3-video-tracking
```

---

### Frontend Calling Wrong API URL

**Symptom:** API requests go to `localhost:8000` instead of the ngrok/Tailscale URL, failing for remote users.

Check and update the env file:
```bash
cat /home/zeeshan/projects/sam3-video-tracking1/sam3_app/frontend/.env.local
```

It should contain:
```env
NEXT_PUBLIC_API_URL=https://sam3-app.ngrok.app
```

Then restart the frontend:
```bash
sudo systemctl restart sam3-video-tracking-frontend
```

> ⚠️ Next.js bakes `NEXT_PUBLIC_*` variables at build/start time. Always restart the frontend service after changing `.env.local`.

---

### Service Fails After Code Update

Restart both backend and frontend:
```bash
sudo systemctl restart sam3-video-tracking sam3-video-tracking-frontend
```

If the backend still fails, check for Python import/runtime errors:
```bash
journalctl -u sam3-video-tracking -n 100 --no-pager | grep -E "ERROR|Traceback"
```

---

### Ngrok Tunnel Not Starting

Check the ngrok service logs:
```bash
journalctl -u ngrok-backend -n 30 --no-pager
journalctl -u ngrok-frontend -n 30 --no-pager
```

Common causes:
- **Auth token expired** — re-add it: `ngrok config add-authtoken <your-token>`
- **Domain conflict / duplicate session** — kill stale processes: `sudo pkill ngrok` then restart services
- **Wrong binary path** — verify: `which ngrok`

---

### WorkingDirectory Error (200/CHDIR)

**Symptom:** `status=200/CHDIR` — systemd can't access the working directory.

```bash
# Verify the path exists
ls /home/zeeshan/projects/sam3-video-tracking1/sam3_app/backend

# Edit the service file if wrong
sudo nano /etc/systemd/system/sam3-video-tracking.service

# Reload and restart
sudo systemctl daemon-reload
sudo systemctl restart sam3-video-tracking
```

> ⚠️ systemd does **not** support `~` in paths — always use full absolute paths like `/home/zeeshan/...`

---

### Binary Not Found (203/EXEC)

**Symptom:** `status=203/EXEC` — systemd can't find/execute the binary in `ExecStart`.

```bash
# Verify the binary exists
ls /home/zeeshan/anaconda3/envs/sam3/bin/uvicorn

# Must use full path in ExecStart — never just 'uvicorn'
ExecStart=/home/zeeshan/anaconda3/envs/sam3/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

---

## Deployment Checklist

After pulling new code or making config changes:

- [ ] Verify `.env.local` has correct `NEXT_PUBLIC_API_URL`
- [ ] Check CORS `allow_origins` includes all active frontend URLs
- [ ] Run `sudo systemctl daemon-reload` if any `.service` file changed
- [ ] `sudo systemctl restart sam3-video-tracking`
- [ ] `sudo systemctl restart sam3-video-tracking-frontend`
- [ ] `sudo systemctl status sam3-video-tracking` — confirm `active (running)`
- [ ] `sudo systemctl status sam3-video-tracking-frontend` — confirm `active (running)`
- [ ] Verify ngrok: `sudo systemctl status ngrok-backend ngrok-frontend`
- [ ] Test frontend: https://object-tracker.ngrok.app
- [ ] Test backend health: https://sam3-app.ngrok.app/health

---

## Quick Reference Card

```bash
# Status of all services
sudo systemctl status sam3-video-tracking sam3-video-tracking-frontend ngrok-backend ngrok-frontend

# Restart everything
sudo systemctl restart sam3-video-tracking sam3-video-tracking-frontend ngrok-backend ngrok-frontend

# Live logs
journalctl -u sam3-video-tracking -f
journalctl -u sam3-video-tracking-frontend -f

# Kill process on a port
sudo kill -9 $(sudo lsof -t -i :8000)
sudo kill -9 $(sudo lsof -t -i :3000)

# Kill all ngrok processes
sudo pkill ngrok

# Reload after editing service files
sudo systemctl daemon-reload
```