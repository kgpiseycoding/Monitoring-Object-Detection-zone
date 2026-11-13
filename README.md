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

For Telegram, revoke any token that has been shared, create a replacement with BotFather, and copy `python_backend/.env.example` to `python_backend/.env`. Fill in the replacement token and chat ID, then start the backend. The `.env` file is git-ignored. To get the chat ID, open your bot in Telegram, press **Start**, send it a message, then read the `message.chat.id` field from `getUpdates`. Keep the replacement token private; do not commit it or paste it into source files. In Detection Zones, enable **Send detection photos to Telegram** for each zone that should send cropped object captures. Telegram delivery is limited to one photo per class per zone every 30 seconds. Object images are sent to Telegram only for zones where this option is enabled.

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

## Notes

- The backend includes a mock object detection fallback when YOLO models are unavailable.
- Detection uses all 80 classes in the bundled YOLO COCO model and can detect faces locally with OpenCV's frontal-face cascade. In Detection Zones, start a camera and draw rectangles by dragging or polygons by clicking points on its live image. Choose which object classes each zone should catch (all classes, including faces, are selected by default); zone events are limited to selected classes whose detection center is inside an enabled zone. Select only `face` in a zone to send padded face crops instead of whole-person crops. The face detector detects faces only; it does not identify who a person is, and may miss profile faces or difficult lighting.
- The UI is built for desktop dashboards with a dark CCTV-style theme.
- Camera state, zones, and event history are persisted in SQLite.
