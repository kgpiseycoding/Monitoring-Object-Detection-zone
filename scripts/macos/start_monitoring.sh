#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PACKAGE_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"
API_PID=""

cleanup() {
    local exit_status=$?
    if [[ -n "$API_PID" ]]; then
        kill "$API_PID" 2>/dev/null || true
        wait "$API_PID" 2>/dev/null || true
    fi
    if [[ "$exit_status" -ne 0 ]]; then
        /usr/bin/osascript -e 'display dialog "Live Monitoring could not start. Open ~/Library/Logs/Live Monitoring/launcher.log for details." buttons {"OK"} with title "Live Monitoring"' >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT

if [[ ! -d "$PACKAGE_DIR/live_monitoring.app" || ! -d "$PACKAGE_DIR/python_backend" ]]; then
    # macOS can translocate a quarantined app bundle away from its sibling files.
    for candidate in "$HOME/Applications/Live Monitoring" "/Applications/Live Monitoring"; do
        if [[ -d "$candidate/live_monitoring.app" && -d "$candidate/python_backend" ]]; then
            PACKAGE_DIR="$candidate"
            break
        fi
    done
fi
if [[ ! -d "$PACKAGE_DIR/live_monitoring.app" || ! -d "$PACKAGE_DIR/python_backend" ]]; then
    for volume in /Volumes/*; do
        for candidate in "$volume/Live Monitoring" "$volume"; do
            if [[ -d "$candidate/live_monitoring.app" && -d "$candidate/python_backend" ]]; then
                PACKAGE_DIR="$candidate"
                break 2
            fi
        done
    done
fi
BACKEND_DIR="$PACKAGE_DIR/python_backend"
APP_PATH="$PACKAGE_DIR/live_monitoring.app"
APP_DATA_DIR="$HOME/Library/Application Support/Live Monitoring"
VENV_DIR="$APP_DATA_DIR/venv"

if [[ ! -d "$APP_PATH" || ! -d "$BACKEND_DIR" ]]; then
    echo "The installed app package is incomplete. Copy the entire Live Monitoring folder into Applications, then reopen Start Live Monitoring."
    exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3.9 or later is required. Install Python, then open this app again."
    echo "https://www.python.org/downloads/macos/"
    exit 1
fi

mkdir -p "$APP_DATA_DIR" "$APP_DATA_DIR/ultralytics"
if [[ ! -f "$APP_DATA_DIR/.env" ]]; then
    printf 'TELEGRAM_BOT_TOKEN=\nTELEGRAM_CHAT_ID=\n' > "$APP_DATA_DIR/.env"
fi

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
    python3 -m venv "$VENV_DIR"
fi

if ! "$VENV_DIR/bin/python" -c \
    'import cv2, fastapi, httpx, numpy, torch, ultralytics, uvicorn' \
    >/dev/null 2>&1; then
    echo "Installing the local API and detection dependencies. This may take several minutes..."
    "$VENV_DIR/bin/python" -m pip install --upgrade pip
    "$VENV_DIR/bin/python" -m pip install -r "$BACKEND_DIR/requirements.txt"
fi

export LIVE_MONITORING_DATA_DIR="$APP_DATA_DIR"
export YOLO_CONFIG_DIR="$APP_DATA_DIR/ultralytics"
cd "$BACKEND_DIR"

API_PID=""
if curl --fail --silent --show-error --max-time 2 \
    http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "Using the API already running at 127.0.0.1:8000."
else
    echo "Starting the local API..."
    "$VENV_DIR/bin/python" -m uvicorn main:app \
        --host 127.0.0.1 --port 8000 &
    API_PID=$!

    ready=0
    for _ in $(seq 1 300); do
        if curl --fail --silent http://127.0.0.1:8000/health >/dev/null 2>&1; then
            ready=1
            break
        fi
        if ! kill -0 "$API_PID" 2>/dev/null; then
            break
        fi
        sleep 1
    done
    if [[ "$ready" -ne 1 ]]; then
        echo "The API did not start. Check the error above and try again."
        exit 1
    fi
fi

echo "API ready."
open "$APP_PATH"

APP_EXECUTABLE="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$APP_PATH/Contents/Info.plist")"
app_started=0
for _ in $(seq 1 60); do
    if pgrep -x "$APP_EXECUTABLE" >/dev/null 2>&1; then
        app_started=1
        break
    fi
    sleep 1
done
if [[ "$app_started" -ne 1 ]]; then
    echo "The dashboard did not start. Open Start Live Monitoring again and check for a macOS app warning."
    exit 1
fi

echo "Dashboard is running. The API will stop when you quit the dashboard."
while pgrep -x "$APP_EXECUTABLE" >/dev/null 2>&1; do
    sleep 2
done
