@echo off
setlocal EnableDelayedExpansion

set "ROOT=%~dp0"
cd /d "%ROOT%"

echo ==========================================
echo   RecoverX - Starting Application
echo ==========================================
echo.

REM Ensure .env exists for local mock mode
if not exist "%ROOT%.env" (
    if exist "%ROOT%.env.example" (
        copy "%ROOT%.env.example" "%ROOT%.env" >nul
        echo [INFO] Created .env from .env.example ^(mock mode^).
    )
)

REM Resolve uvicorn command (prefer local .venv if present)
set "UVICORN_CMD="
if exist "%ROOT%.venv\Scripts\uvicorn.exe" (
    set "PATH=%ROOT%.venv\Scripts;%PATH%"
    set "UVICORN_CMD=uvicorn"
) else (
    where uvicorn >nul 2>&1
    if not errorlevel 1 (
        set "UVICORN_CMD=uvicorn"
    ) else (
        where python >nul 2>&1
        if not errorlevel 1 (
            set "UVICORN_CMD=python -m uvicorn"
        )
    )
)

if "%UVICORN_CMD%"=="" (
    echo [ERROR] Could not find uvicorn or python in PATH.
    echo         Install dependencies with: pip install -r requirements.txt
    pause
    exit /b 1
)

REM Verify npm is available
where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Could not find npm in PATH. Please install Node.js.
    pause
    exit /b 1
)

REM Install frontend dependencies if missing
if not exist "%ROOT%frontend\node_modules" (
    echo [INFO] Installing frontend dependencies...
    pushd "%ROOT%frontend"
    call npm.cmd install
    if errorlevel 1 (
        popd
        echo [ERROR] npm install failed.
        pause
        exit /b 1
    )
    popd
)

REM Start FastAPI Backend (port 8000)
set "BACKEND_RUNNING=0"
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":8000 .*LISTENING"') do (
    if not "%%a"=="0" set "BACKEND_RUNNING=1"
)

if "!BACKEND_RUNNING!"=="1" (
    echo [SKIP] Backend is already running on port 8000.
) else (
    echo [START] Launching FastAPI backend on http://127.0.0.1:8000 ...
    start "RecoverX Backend" /D "%ROOT%" cmd /k "%UVICORN_CMD% main:app --reload --host 127.0.0.1 --port 8000"
)

REM Start React/Vite Frontend (port 5173)
set "FRONTEND_RUNNING=0"
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":5173 .*LISTENING"') do (
    if not "%%a"=="0" set "FRONTEND_RUNNING=1"
)

if "!FRONTEND_RUNNING!"=="1" (
    echo [SKIP] Frontend is already running on port 5173.
) else (
    echo [START] Launching Vite frontend on http://localhost:5173 ...
    start "RecoverX Frontend" /D "%ROOT%frontend" cmd /k "npm.cmd run dev"
)

echo.
echo Waiting for servers to initialize...
ping -n 5 127.0.0.1 >nul

echo.
echo ==========================================
echo   RecoverX is running!
echo   Frontend UI   : http://localhost:5173
echo   Backend API   : http://127.0.0.1:8000
echo   API Docs      : http://127.0.0.1:8000/docs
echo   Static Console: http://127.0.0.1:8000/
echo.
echo   Run stop.bat to shut down both servers.
echo ==========================================
echo.

if /I not "%~1"=="--no-browser" start "" "http://localhost:5173"
endlocal
