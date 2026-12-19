@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ==================================================
echo   Starting CLARIVIO (Single Unified Server)
echo ==================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at .venv\Scripts\python.exe
    pause
    exit /b 1
)

REM 1. Ensure Ollama is running on 127.0.0.1:11434
powershell -NoProfile -Command "try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 11434); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>nul
if errorlevel 1 (
    where ollama >nul 2>nul
    if not errorlevel 1 (
        echo [1/3] Starting Ollama AI service...
        start "" /min ollama serve
        timeout /t 2 /nobreak >nul
    ) else (
        echo [WARN] Ollama was not found on PATH. AI analysis needs Ollama running on port 11434.
    )
) else (
    echo [1/3] Ollama AI service already running.
)

REM 2. Build latest Frontend bundle into frontend\dist\
where npm >nul 2>nul
if not errorlevel 1 (
    echo [2/3] Building frontend into single server bundle...
    call npm --prefix frontend run build
    if errorlevel 1 (
        if not exist "frontend\dist\index.html" (
            echo [ERROR] Frontend build failed and no frontend\dist\index.html exists.
            pause
            exit /b 1
        )
        echo [WARN] Frontend build reported an issue; using existing frontend\dist\ build.
    )
) else (
    if not exist "frontend\dist\index.html" (
        echo [ERROR] npm not found and frontend\dist\index.html does not exist.
        pause
        exit /b 1
    )
    echo [2/3] Using existing frontend bundle in frontend\dist\.
)

REM 3. Check if unified server is already running on 127.0.0.1:8000
powershell -NoProfile -Command "try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 8000); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 (
    echo [3/3] CLARIVIO is already running at http://127.0.0.1:8000/
    start "" http://127.0.0.1:8000/
    exit /b 0
)

echo [3/3] Launching CLARIVIO server on http://127.0.0.1:8000/ ...
echo       Press Ctrl+C in this window to stop CLARIVIO.
echo.
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000/"
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

