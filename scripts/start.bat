@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0\.."
if not defined PORT set "PORT=8000"
if not defined ENABLE_LIVE_TRACKING set "ENABLE_LIVE_TRACKING=1"
if "%~1"=="--no-yolo" set "ENABLE_LIVE_TRACKING=0"

if exist ".venv\Scripts\python.exe" (
    set "VENV_DIR=.venv"
) else (
    echo Creating virtual environment in .venv...
    py -3 -m venv .venv 2>nul || python -m venv .venv
    if errorlevel 1 (
        echo Python 3 was not found. Install Python 3 and try again.
        pause
        exit /b 1
    )
    set "VENV_DIR=.venv"
)

set "PY=%VENV_DIR%\Scripts\python.exe"
set "UVICORN=%VENV_DIR%\Scripts\uvicorn.exe"
set "STAMP=%VENV_DIR%\.deps_sha256"

for /f "delims=" %%H in ('powershell -NoProfile -Command "(Get-FileHash requirements.txt -Algorithm SHA256).Hash"') do set "REQ_HASH=%%H"
set "OLD_HASH="
if exist "%STAMP%" set /p OLD_HASH=<"%STAMP%"

if not "%REQ_HASH%"=="%OLD_HASH%" (
    echo Installing dependencies from requirements.txt...
    "%PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Failed to install dependencies.
        pause
        exit /b 1
    )
    >"%STAMP%" echo %REQ_HASH%
)

set "URL=http://127.0.0.1:%PORT%"
echo Starting Indoor Asset Tracking server on %URL% (ENABLE_LIVE_TRACKING=%ENABLE_LIVE_TRACKING%)...
start "" cmd /c "timeout /t 4 /nobreak >nul && start %URL%"
"%UVICORN%" api.app:app --host 0.0.0.0 --port %PORT%
