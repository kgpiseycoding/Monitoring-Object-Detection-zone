# Live Monitoring Object Detection System

This project is a Python desktop application built with PySide6 and a Python FastAPI backend for live monitoring and object detection.

## Projects

- `python_desktop/` – PySide6 desktop UI for monitoring, camera management, zones, events, and settings.
- `python_backend/` – FastAPI service with SQLite-backed persistence and mock/YOLO-backed detection processing.

## Prerequisites

- Python 3.9+ (64-bit on Windows)

## Run from source

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r python_backend/requirements.txt
python -m python_desktop
```

On Windows, create the environment with `py -3 -m venv .venv` and activate it with `.venv\Scripts\activate`. The desktop app starts and stops its local API automatically. It can also connect to a different API URL configured in Settings.

Set the backend URL and Telegram bot token/chat ID in the app's **Settings** screen. Telegram credentials are written to the private, git-ignored data directory and the bot token is never returned by the API. To get the chat ID, open your bot in Telegram, press **Start**, send it a message, then read the `message.chat.id` field from `getUpdates`. Keep the bot token private. In Detection Zones, enable **Send detection photos to Telegram** for each zone that should send captures.

The API is available at `http://127.0.0.1:8000` while the desktop app is running.

## Installers

The macOS DMG and Windows installer contain the Python UI and backend source. Build them on their respective platforms using `scripts/package_macos.sh` or `scripts/package_windows.ps1`. The Windows build requires Inno Setup 6. On first launch, Python 3.9+ and an internet connection are required to install application dependencies. Telegram credentials, the database, and snapshots stay under the platform's private application-data directory; installers do not contain credentials.

The **Build installers** GitHub Actions workflow builds macOS and Windows installers on their respective platforms. Run it manually from the Actions tab or push a `v*` tag, then download the artifacts from the workflow run. The installers do not contain Telegram credentials.

## Notes

- The backend includes a mock object detection fallback when YOLO models are unavailable.
- Detection uses all 80 classes in the bundled YOLO COCO model with a 0.25 confidence threshold and a 512-pixel inference size; smaller or distant objects may still be harder to detect. Faces are detected locally with higher-resolution frontal and profile cascades, including mirrored profile checks; occlusion, very small faces, poor lighting, and motion can still cause misses. Custom object names can be selected as zone filters, but the bundled model cannot recognize classes it was not trained on. In Detection Zones, start a camera and draw rectangles by dragging or polygons by clicking points on its live image. Choose which object classes each zone should catch (all classes, including faces, are selected by default); zone events are limited to selected classes whose detection center is inside an enabled zone. Select only `face` in a zone to send padded face crops instead of whole-person crops.
- RTSP IP cameras are opened over TCP to reduce corruption from lost network packets. A scrambled or frozen camera image can still indicate a camera/network/encoder problem; test the stream in VLC and check the camera's RTSP settings and bitrate.
- The desktop UI is Python/PySide6 with a dark monitoring-dashboard theme.
- Camera state, zones, and event history are persisted in SQLite.
