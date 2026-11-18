#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_DIR="$ROOT_DIR/flutter_app/build"
TAG="$(date +%Y%m%d-%H%M%S)"
PACKAGE_ROOT="$BUILD_DIR/macos-package-$TAG"
PACKAGE_DIR="$PACKAGE_ROOT/Live Monitoring"
LAUNCHER_APP="$PACKAGE_DIR/Start Live Monitoring.app"
DMG_PATH="$BUILD_DIR/LiveMonitoring-macOS-full-$TAG.dmg"

cd "$ROOT_DIR/flutter_app"
flutter build macos --release

mkdir -p "$PACKAGE_DIR"
ditto \
    "$BUILD_DIR/macos/Build/Products/Release/live_monitoring.app" \
    "$PACKAGE_DIR/live_monitoring.app"
BACKEND_PACKAGE_DIR="$PACKAGE_DIR/python_backend"
mkdir -p "$BACKEND_PACKAGE_DIR"
for directory in api camera config database detection events notifications tracking zones; do
    rsync -a --exclude='__pycache__/' \
        "$ROOT_DIR/python_backend/$directory/" \
        "$BACKEND_PACKAGE_DIR/$directory/"
done
for file in \
    __init__.py \
    app_settings.py \
    main.py \
    requirements.txt \
    yolo11n.pt \
    .env.example
do
    cp "$ROOT_DIR/python_backend/$file" "$BACKEND_PACKAGE_DIR/$file"
done

osacompile \
    -o "$LAUNCHER_APP" \
    "$SCRIPT_DIR/macos/StartMonitoring.applescript"
mkdir -p "$LAUNCHER_APP/Contents/Resources"
cp "$SCRIPT_DIR/macos/start_monitoring.sh" \
    "$LAUNCHER_APP/Contents/Resources/start_monitoring.sh"
chmod +x "$LAUNCHER_APP/Contents/Resources/start_monitoring.sh"
codesign --force --deep --sign - "$LAUNCHER_APP"
cp "$SCRIPT_DIR/macos/INSTALL.txt" "$PACKAGE_DIR/INSTALL.txt"

hdiutil create \
    -volname "Live Monitoring" \
    -srcfolder "$PACKAGE_ROOT" \
    -format UDZO \
    "$DMG_PATH"
hdiutil verify "$DMG_PATH"

echo "Created $DMG_PATH"
