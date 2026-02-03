@echo off
REM SAM3 Video Tracker - Windows Startup Script

echo Starting SAM3 Video Tracker...

REM Check if running in the right directory
if not exist "backend" (
    echo Error: Please run this script from the sam3_app directory
    exit /b 1
)
if not exist "frontend" (
    echo Error: Please run this script from the sam3_app directory
    exit /b 1
)

REM Start backend in a new window
echo Starting backend server...
echo Note: Make sure your conda environment with SAM3 is activated
start "SAM3 Backend" cmd /k "cd backend && uvicorn main:app --host 0.0.0.0 --port 8000 --reload"

REM Wait for backend to start
timeout /t 3 /nobreak > nul

REM Start frontend in a new window
echo Starting frontend server...
start "SAM3 Frontend" cmd /k "cd frontend && npm run dev"

echo.
echo ==========================================
echo SAM3 Video Tracker is starting!
echo ==========================================
echo Frontend: http://localhost:3000
echo Backend:  http://localhost:8000
echo API Docs: http://localhost:8000/docs
echo.
echo Close the terminal windows to stop
echo ==========================================
