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
rsync -a \
    --exclude='.env' \
    --exclude='.venv/' \
    --exclude='data/' \
    --exclude='snapshots/' \
    --exclude='tests/' \
    --exclude='/#/' \
    --exclude='/first/' \
    --exclude='/only/' \
    --exclude='/time/' \
    --exclude='__pycache__/' \
    --exclude='*.pyc' \
    "$ROOT_DIR/python_backend/" \
    "$PACKAGE_DIR/python_backend/"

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
