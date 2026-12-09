#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_DIR="$ROOT_DIR/build"
if [[ -n "${APP_VERSION:-}" ]]; then
    TAG="v$APP_VERSION"
    DMG_PATH="$BUILD_DIR/LiveMonitoring-macOS-full-v$APP_VERSION.dmg"
else
    TAG="$(date +%Y%m%d-%H%M%S)"
    DMG_PATH="$BUILD_DIR/LiveMonitoring-macOS-full-$TAG.dmg"
fi
PACKAGE_ROOT="$BUILD_DIR/macos-package-$TAG"
PACKAGE_DIR="$PACKAGE_ROOT/Live Monitoring"
LAUNCHER_APP="$PACKAGE_DIR/Start Live Monitoring.app"

mkdir -p "$PACKAGE_DIR"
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
rsync -a --exclude='__pycache__/' \
    --exclude='tests/' \
    "$ROOT_DIR/python_desktop/" \
    "$PACKAGE_DIR/python_desktop/"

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
