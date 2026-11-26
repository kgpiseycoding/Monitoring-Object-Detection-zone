#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PACKAGE_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"

show_startup_error() {
    local exit_status=$?
    if [[ "$exit_status" -ne 0 ]]; then
        /usr/bin/osascript -e 'display dialog "Live Monitoring could not start. Open ~/Library/Logs/Live Monitoring/launcher.log for details." buttons {"OK"} with title "Live Monitoring"' >/dev/null 2>&1 || true
    fi
}
trap show_startup_error EXIT

if [[ ! -d "$PACKAGE_DIR/python_desktop" || ! -d "$PACKAGE_DIR/python_backend" ]]; then
    # macOS can translocate a quarantined app bundle away from its sibling files.
    for candidate in "$HOME/Applications/Live Monitoring" "/Applications/Live Monitoring"; do
        if [[ -d "$candidate/python_desktop" && -d "$candidate/python_backend" ]]; then
            PACKAGE_DIR="$candidate"
            break
        fi
    done
fi
if [[ ! -d "$PACKAGE_DIR/python_desktop" || ! -d "$PACKAGE_DIR/python_backend" ]]; then
    for volume in /Volumes/*; do
        for candidate in "$volume/Live Monitoring" "$volume"; do
            if [[ -d "$candidate/python_desktop" && -d "$candidate/python_backend" ]]; then
                PACKAGE_DIR="$candidate"
                break 2
            fi
        done
    done
fi
BACKEND_DIR="$PACKAGE_DIR/python_backend"
APP_DATA_DIR="$HOME/Library/Application Support/Live Monitoring"
VENV_DIR="$APP_DATA_DIR/venv"

if [[ ! -d "$PACKAGE_DIR/python_desktop" || ! -d "$BACKEND_DIR" ]]; then
    echo "The installed app package is incomplete. Copy the entire Live Monitoring folder into Applications, then reopen Start Live Monitoring."
    exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3.9 or later is required. Install Python, then open this app again."
    echo "https://www.python.org/downloads/macos/"
    exit 1
fi

mkdir -p "$APP_DATA_DIR" "$APP_DATA_DIR/ultralytics"

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
    python3 -m venv "$VENV_DIR"
fi

if ! "$VENV_DIR/bin/python" -c \
    'import cv2, fastapi, httpx, numpy, PySide6, torch, ultralytics, uvicorn, websocket' \
    >/dev/null 2>&1; then
    echo "Installing the local API and detection dependencies. This may take several minutes..."
    "$VENV_DIR/bin/python" -m pip install --upgrade pip
    "$VENV_DIR/bin/python" -m pip install -r "$BACKEND_DIR/requirements.txt"
fi

export LIVE_MONITORING_DATA_DIR="$APP_DATA_DIR"
export YOLO_CONFIG_DIR="$APP_DATA_DIR/ultralytics"
cd "$PACKAGE_DIR"
echo "Starting the Python desktop application..."
"$VENV_DIR/bin/python" -m python_desktop
