# Live Monitoring Object Detection System

This workspace contains a Flutter desktop dashboard and a Python FastAPI backend for a live monitoring and object detection system.

## Projects

- `flutter_app/` – Flutter dashboard UI for monitoring, camera management, zones, events, and reporting.
- `python_backend/` – FastAPI service with SQLite-backed persistence and mock/YOLO-backed detection processing.

## Prerequisites

- Flutter SDK (3.13+)
- Dart SDK
- Python 3.9+

## Backend

```bash
cd python_backend
python3 -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Set the backend URL and Telegram bot token/chat ID in the app's **Settings** screen. The API URL is checked before it is saved on the computer running the dashboard. Telegram credentials are written to the backend's private, git-ignored `.env` file and take effect immediately; the bot token is never returned by the API. You can also configure Telegram before startup by copying `python_backend/.env.example` to `python_backend/.env`. To get the chat ID, open your bot in Telegram, press **Start**, send it a message, then read the `message.chat.id` field from `getUpdates`. Keep the bot token private and revoke any token that has been shared. In Detection Zones, enable **Send detection photos to Telegram** for each zone that should send cropped object captures. Each eligible camera/zone/object type is queued at most once every 2 seconds, matching the event capture cadence. A single sender delivers queued photos in order, at up to one message per second; a burst may therefore cause a delay. Object images are sent only for enabled zones with the object class selected. The local sound cue plays when a capture is recorded, independent of Telegram delivery.

API is available at:

- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/api/cameras
- http://127.0.0.1:8000/ws/monitoring
- http://127.0.0.1:8000/ws/events

## Flutter app

```bash
cd flutter_app
flutter pub get
flutter run -d macos
```

For desktop, the same app can run on Linux or Windows using the platform targets selected during scaffold.

The macOS DMG includes the dashboard and local API. Run `scripts/package_macos.sh` on a Mac to build it. On the target Mac, copy the complete `Live Monitoring` folder from the DMG into Applications and open **Start Live Monitoring** from that copied folder, not directly from the DMG. On first launch, Python 3.9+ and an internet connection are required to install backend dependencies. The launcher starts the API in the background without opening Terminal and stops it when you quit the dashboard. Startup logs are saved to `~/Library/Logs/Live Monitoring/launcher.log`. It creates an empty private settings file at `~/Library/Application Support/Live Monitoring/.env` and stores the database and snapshots there. Telegram credentials must be entered on the Mac that runs the app; never include `.env` in the DMG or commit it. An unsigned build may require Control-clicking the launcher and choosing **Open**; if the warning only offers **Done**, use **Open Anyway** in System Settings > Privacy & Security.

The Windows installer includes the dashboard and local API. Build it on Windows with `scripts/package_windows.ps1` after installing Flutter, Visual Studio's C++ desktop build tools, and Inno Setup 6. The installer creates a Start menu shortcut that starts the API and then opens the dashboard. The first launch requires Python 3.9+ and an internet connection to install backend dependencies; keep the console window open while monitoring. Database, snapshots, and the private `.env` file are stored under `%LOCALAPPDATA%\Live Monitoring`.

The **Build installers** GitHub Actions workflow builds macOS and Windows installers on their respective platforms. Run it manually from the Actions tab or push a `v*` tag, then download the artifacts from the workflow run. The installers do not contain Telegram credentials.

## Notes

- The backend includes a mock object detection fallback when YOLO models are unavailable.
- Detection uses all 80 classes in the bundled YOLO COCO model with a 0.25 confidence threshold and a 512-pixel inference size; smaller or distant objects may still be harder to detect. Faces are detected locally with higher-resolution frontal and profile cascades, including mirrored profile checks; occlusion, very small faces, poor lighting, and motion can still cause misses. Custom object names can be selected as zone filters, but the bundled model cannot recognize classes it was not trained on. In Detection Zones, start a camera and draw rectangles by dragging or polygons by clicking points on its live image. Choose which object classes each zone should catch (all classes, including faces, are selected by default); zone events are limited to selected classes whose detection center is inside an enabled zone. Select only `face` in a zone to send padded face crops instead of whole-person crops.
- RTSP IP cameras are opened over TCP to reduce corruption from lost network packets. A scrambled or frozen camera image can still indicate a camera/network/encoder problem; test the stream in VLC and check the camera's RTSP settings and bitrate.
- The UI is built for desktop dashboards with a dark CCTV-style theme.
- Camera state, zones, and event history are persisted in SQLite.
