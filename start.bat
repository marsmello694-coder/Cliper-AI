@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "BRAND_NAME=Cliper AI"
for /f "usebackq delims=" %%N in (`node -e "process.stdout.write(require('./brand.json').name)" 2^>nul`) do set "BRAND_NAME=%%N"
title %BRAND_NAME%

echo ===================================================
echo   Starting %BRAND_NAME%
echo ===================================================

where node >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Node.js 18+ was not found.
  echo Install it from https://nodejs.org/ and reopen this window.
  pause
  exit /b 1
)
where npm >nul 2>&1
if errorlevel 1 (
  echo [ERROR] npm was not found. Reinstall Node.js 18+ from https://nodejs.org/
  pause
  exit /b 1
)

for /f "delims=" %%V in ('node -p "process.versions.node.split('.')[0]"') do set "NODE_MAJOR=%%V"
if !NODE_MAJOR! LSS 18 (
  echo [ERROR] Node.js is too old. Install Node.js 18 or newer.
  node -v
  pause
  exit /b 1
)
echo [OK] Node.js
node -v

set "PY_CMD="
where py >nul 2>&1 && set "PY_CMD=py -3"
if not defined PY_CMD (
  where python >nul 2>&1 && set "PY_CMD=python"
)
if not defined PY_CMD (
  echo [ERROR] Python 3.10, 3.11, or 3.12 is required.
  echo Install Python 3.11 from https://www.python.org/downloads/ and check "Add Python to PATH".
  pause
  exit /b 1
)

!PY_CMD! -c "import sys; raise SystemExit(0 if (3, 10) <= sys.version_info[:2] <= (3, 12) else 1)"
if errorlevel 1 (
  echo [ERROR] Python must be 3.10, 3.11, or 3.12. Python 3.13+ is not supported yet.
  !PY_CMD! --version
  echo Install Python 3.11 from https://www.python.org/downloads/
  pause
  exit /b 1
)
echo [OK] Python
!PY_CMD! --version

where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo [ERROR] FFmpeg was not found.
  echo Install it with: winget install Gyan.FFmpeg
  echo Then close this window and run start.bat again.
  pause
  exit /b 1
)
echo [OK] FFmpeg found

if not exist "%~dp0venv\Scripts\python.exe" (
  echo [INFO] Creating Python virtualenv in .\venv
  !PY_CMD! -m venv "%~dp0venv"
  if errorlevel 1 (
    echo [ERROR] Could not create the virtualenv.
    pause
    exit /b 1
  )
)

set "VENV_PY=%~dp0venv\Scripts\python.exe"
set "STAMP=%~dp0venv\.deps-stamp"
set "NEED_PIP=0"
if not exist "%STAMP%" set "NEED_PIP=1"
if exist "%STAMP%" (
  set "CLIPER_REQ=%~dp0requirements.txt"
  set "CLIPER_STAMP=%STAMP%"
  "%VENV_PY%" -c "import os,sys; req=os.environ['CLIPER_REQ']; stamp=os.environ['CLIPER_STAMP']; sys.exit(0 if os.path.exists(stamp) and os.path.getmtime(stamp)>=os.path.getmtime(req) else 1)"
  if errorlevel 1 set "NEED_PIP=1"
)
if "!NEED_PIP!"=="1" (
  echo [INFO] Installing Python dependencies. The first run can take several minutes...
  "%VENV_PY%" -m pip install --upgrade pip
  "%VENV_PY%" -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 (
    echo [ERROR] pip install failed. See the messages above.
    pause
    exit /b 1
  )
  echo ok>"%STAMP%"
) else (
  echo [OK] Python dependencies already installed
)

if not exist "%~dp0node_modules" (
  echo [INFO] Installing Node dependencies...
  call npm install
  if errorlevel 1 (
    echo [ERROR] npm install failed.
    pause
    exit /b 1
  )
) else (
  echo [OK] Node dependencies already installed
)

echo.
echo Both servers are starting. Open the Web App URL printed below.
echo.
node "%~dp0scripts\dev.js"
if errorlevel 1 (
  echo.
  echo [WARNING] %BRAND_NAME% stopped with an error. Read the messages above.
  pause
)
