#!/usr/bin/env bash
# One-click launcher for macOS / Linux.
# Checks Node 18+, Python 3.10–3.12, and FFmpeg, installs deps into ./venv, then starts both servers.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

BRAND_NAME="$(node -e "process.stdout.write(require('./brand.json').name)" 2>/dev/null || echo "Cliper AI")"

echo "==================================================="
echo "  Starting ${BRAND_NAME}"
echo "==================================================="

fail() {
  echo ""
  echo "[ERROR] $*"
  exit 1
}

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  fail "Node.js 18+ is required. Install it from https://nodejs.org/"
fi

NODE_MAJOR="$(node -p "process.versions.node.split('.')[0]")"
if [ "${NODE_MAJOR}" -lt 18 ]; then
  fail "Node.js $(node -v) is too old. Install Node.js 18 or newer."
fi
echo "[OK] Node.js $(node -v)"

pick_python() {
  for candidate in python3.12 python3.11 python3.10 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; raise SystemExit(0 if (3, 10) <= sys.version_info[:2] <= (3, 12) else 1)' >/dev/null 2>&1; then
        echo "$candidate"
        return 0
      fi
    fi
  done
  return 1
}

if ! PY_BIN="$(pick_python)"; then
  fail "Python 3.10, 3.11, or 3.12 is required. Python 3.13+ is not supported yet (PyTorch / OpenCV). Install Python 3.11 from https://www.python.org/downloads/"
fi
echo "[OK] Python $("$PY_BIN" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))') ($PY_BIN)"

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[ERROR] FFmpeg was not found."
  echo "  macOS:  brew install ffmpeg-full"
  echo "  Linux:  sudo apt update && sudo apt install ffmpeg"
  exit 1
fi
echo "[OK] FFmpeg $(ffmpeg -version | head -n 1 | awk '{print $3}')"
if ! ffmpeg -hide_banner -filters 2>/dev/null | grep -q " subtitles "; then
  echo "[WARN] This FFmpeg build has no libass 'subtitles' filter. Captions will fail until you install one (macOS: brew install ffmpeg-full)."
fi

if [ ! -d "$SCRIPT_DIR/venv/bin" ]; then
  echo "[INFO] Creating Python virtualenv in ./venv"
  "$PY_BIN" -m venv "$SCRIPT_DIR/venv"
fi
# shellcheck disable=SC1091
source "$SCRIPT_DIR/venv/bin/activate"
PY_BIN="$SCRIPT_DIR/venv/bin/python"

REQ_FILE="$SCRIPT_DIR/requirements.txt"
STAMP="$SCRIPT_DIR/venv/.deps-stamp"
if [ ! -f "$STAMP" ] || [ "$REQ_FILE" -nt "$STAMP" ]; then
  echo "[INFO] Installing Python dependencies (first run can take several minutes)..."
  "$PY_BIN" -m pip install --upgrade pip
  "$PY_BIN" -m pip install -r "$REQ_FILE"
  touch "$STAMP"
else
  echo "[OK] Python dependencies already installed"
fi

if [ ! -d "$SCRIPT_DIR/node_modules" ]; then
  echo "[INFO] Installing Node dependencies..."
  npm install
else
  echo "[OK] Node dependencies already installed"
fi

echo ""
echo "Both servers are starting. Open the Web App URL printed below."
echo ""
exec node "$SCRIPT_DIR/scripts/dev.js"
