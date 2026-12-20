@echo off
setlocal EnableDelayedExpansion

echo ==========================================
echo   RecoverX - Stopping Application
echo ==========================================
echo.

call :stop_port 8000 "FastAPI Backend"
call :stop_port 5173 "Vite Frontend"

REM Close leftover server console windows by title if still open
taskkill /FI "WINDOWTITLE eq RecoverX Backend*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq RecoverX Frontend*" /T /F >nul 2>&1

echo.
echo ==========================================
echo   RecoverX shutdown complete.
echo ==========================================
echo.
endlocal
exit /b 0

:stop_port
set "PORT=%~1"
set "NAME=%~2"
set "FOUND=0"

for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":%PORT% .*LISTENING"') do (
    if not "%%a"=="0" (
        set "PID=%%a"
        taskkill /PID !PID! /T /F >nul 2>&1
        if not errorlevel 1 (
            echo [STOP] Stopped %NAME% ^(port %PORT%, PID !PID!^).
            set "FOUND=1"
        )
    )
)

if "!FOUND!"=="0" (
    echo [INFO] %NAME% ^(port %PORT%^) was not running.
)
exit /b 0
