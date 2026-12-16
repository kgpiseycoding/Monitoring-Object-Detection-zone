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

The Windows installer is a standalone 64-bit application for Windows 10 and 11. The PyInstaller configuration in `MonitoringObjectDetection.spec` bundles Python, the PySide6 UI, FastAPI backend, CUDA-enabled PyTorch with CPU fallback, OpenCV resources, and the YOLO11n model. End users do not need Python, an IDE, or internet access to install or launch it. On computers without a compatible NVIDIA GPU, inference falls back to CPU; CUDA acceleration requires a compatible NVIDIA driver.

To build locally on Windows, install 64-bit Python 3.11 and Inno Setup 6, then run `build_windows.bat`. It creates `build/installer/MonitoringObjectDetection_Setup.exe`. For a GitHub release, push a semantic-version tag such as `v1.0.0`; GitHub Actions builds the Windows installer and macOS DMG, then attaches both files to the release. The Windows build is standalone. The macOS DMG is the existing source-based package and requires Python 3.9+ on the target Mac; its dependencies are installed on first launch.

### Publish a release

Commit and push the changes to release, then create and push a version tag:

```bash
git tag -a v1.0.0 -m "Release v1.0.0"
git push origin v1.0.0
```

The `v*` tag starts `.github/workflows/release.yml`. The tag's version (without the leading `v`) is used for the Windows installer and versioned macOS DMG filename. After the Windows tests and both platform builds succeed, the workflow creates a GitHub Release with generated release notes and uploads the installers. Tags such as `v1.0.0-rc.1` are marked as prereleases. The standalone **Build Windows installer** and **Build macOS installer** workflows remain available for manual builds. No custom Windows or macOS application icon is currently tracked, so the platform defaults are used.

On a clean Windows 10/11 x64 computer, double-click the downloaded setup file, complete the wizard, and launch the app from Start or the optional desktop shortcut. Uninstall it through Windows **Installed apps**. The application keeps its database, snapshots, videos, Ultralytics settings, and `desktop.log`/`backend.log` files in `%LOCALAPPDATA%\Live Monitoring`, not in the protected installation directory. The installer excludes `.env`, log, and database files and does not contain Telegram credentials. No Windows `.ico` asset currently exists, so Windows uses the default executable and installer icon.

### Redistribution licensing

Review [THIRD_PARTY_NOTICES.txt](./THIRD_PARTY_NOTICES.txt) before distributing the installer. In particular, Ultralytics identifies its community software as AGPL-3.0 and requires an Enterprise License for commercial or proprietary deployment that does not comply with AGPL; confirm the obligations for this project and the bundled model before publishing releases. Qt/PySide6 and CUDA dependency licenses also apply. This notice is not legal advice.

## Notes

- The backend includes a mock object detection fallback when YOLO models are unavailable.
- Detection targets up to 10 passes per second per connected camera; actual throughput depends on inference speed and the number of cameras. CPU inference uses at most four Torch threads. Slow inference cycles do not add an extra cooldown, and async camera processing yields so preview updates remain responsive. The live preview targets up to 20 frames per second, resized to at most 1280 pixels on its longest side and encoded at JPEG quality 85; actual throughput depends on camera count, network, and hardware. Detection boxes and counts update at the inference cadence, while camera capture and zone video recording continue at the camera's frame rate.
- Detection uses all 80 classes in the bundled YOLO COCO model with a configurable confidence threshold (50% by default) and a 512-pixel inference size; smaller or distant objects may still be harder to detect. Raising the threshold suppresses weak guesses but can also hide real small or distant objects. Faces are detected locally with higher-resolution frontal and profile cascades, including mirrored profile checks, and are kept only when their center is inside a detected person box to reduce false positives. Face alerts follow the associated person's foot-point for zone membership; person detections also use their foot-point, while other objects use their center. This can miss faces when the person detector misses the person; occlusion, very small faces, poor lighting, and motion can also cause misses. Custom object names can be selected as zone filters, but the bundled model cannot recognize classes it was not trained on. In Detection Zones, start a camera and draw rectangles by dragging or polygons by clicking points on its live image. Choose which object classes each zone should catch (all classes, including faces, are selected by default); zone visits are limited to selected classes whose zone point is inside an enabled zone.
- Polygon zones must be drawn by clicking each corner once without crossing edges. New outlines with repeated points or self-crossings are rejected; existing invalid outlines are labeled and should be redrawn.
- Overlapping detections of the same class and location within one second share a zone visit, preventing duplicate captures when the tracker briefly assigns a new ID to the same subject.
- RTSP IP cameras are opened over TCP to reduce corruption from lost network packets. A scrambled or frozen camera image can still indicate a camera/network/encoder problem; test the stream in VLC and check the camera's RTSP settings and bitrate.
- The desktop UI is Python/PySide6 with a dark monitoring-dashboard theme.
- Camera state, zones, and event history are persisted in SQLite.
- Only detections whose centers fall inside enabled zones create events or captures; detections outside zones are ignored. The default zone catches all object classes, including faces. Enabled zones record separate `ENTER` and `EXIT` events for selected object classes; an `EXIT` waits until the subject remains outside for 0.5 seconds to reduce boundary flicker. One full-frame MP4 is recorded per active zone period at the camera's reported frame rate and shared by all eligible tracked objects in that period; currently detected in-zone subjects are highlighted while inference continues. Recording ends when the zone is clear; a detection gap of up to five seconds does not end it, and camera-frame outages pause this grace period rather than counting as an empty zone. Event snapshots and Telegram photos are cropped around their subject without detection boxes; when a face is detected inside a person box, the still uses the person box to show more of the subject. The Events page lists newest events first and shows **Recording...** while activity continues and a **Play** button when the shared clip is ready; its object, camera, zone, and event filters can be combined to narrow the history. Older records without a zone are labeled **No zone (legacy)** and are kept in history. Entry and exit snapshots and completed clips are stored locally under the application data directory. Enable **Send zone photos and clips to Telegram** in a zone to send one entry photo when activity starts, one exit photo when it ends, and the completed video. Clips are retained until manually deleted.
