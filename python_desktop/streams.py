import base64
import json
import logging
import time
from urllib.parse import urlsplit, urlunsplit

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage
from websocket import WebSocketApp


_MONITORING_FRAME_MIN_INTERVAL_SECONDS = 1 / 20
logger = logging.getLogger(__name__)


def websocket_url(base_url, path):
    parts = urlsplit(base_url)
    scheme = 'wss' if parts.scheme == 'https' else 'ws'
    return urlunsplit((scheme, parts.netloc, path, '', ''))


class JsonWebSocketThread(QThread):
    message_received = Signal(dict)
    connection_changed = Signal(bool, str)

    def __init__(self, base_url, path, parent=None):
        super().__init__(parent)
        self.url = websocket_url(base_url, path)
        self.path = path
        self._socket = None
        self._last_frame_at = {}
        self._preview_enabled = False
        self._is_connected = False

    def set_preview_enabled(self, enabled):
        self._preview_enabled = bool(enabled)
        if self._socket is not None and self._is_connected:
            self._send_preview_subscription(self._socket)

    def _send_preview_subscription(self, socket):
        try:
            socket.send(json.dumps({
                'type': 'preview_subscription',
                'enabled': self._preview_enabled,
            }))
        except Exception as error:
            self._is_connected = False
            self.connection_changed.emit(False, str(error))
            return False
        return True

    def run(self):
        while not self.isInterruptionRequested():
            self._socket = WebSocketApp(
                self.url,
                on_open=self._on_open,
                on_message=self._on_message,
                on_error=self._on_error,
                on_close=self._on_close,
            )
            self._socket.run_forever(ping_interval=20, ping_timeout=10)
            if not self.isInterruptionRequested():
                self.msleep(1500)

    def stop(self):
        self.requestInterruption()
        if self._socket is not None:
            self._socket.close()
        self.wait(3000)

    def _on_open(self, _socket):
        self._is_connected = True
        if self._send_preview_subscription(_socket):
            self.connection_changed.emit(True, '')

    def _on_message(self, _socket, message):
        try:
            payload = json.loads(message)
        except (TypeError, json.JSONDecodeError):
            return
        if not isinstance(payload, dict):
            return
        if self.path == '/ws/monitoring' and payload.get('type') == 'frame':
            if not self._preview_enabled:
                return
            camera_id = payload.get('camera_id')
            now = time.monotonic()
            if (
                now - self._last_frame_at.get(camera_id, 0)
                < _MONITORING_FRAME_MIN_INTERVAL_SECONDS
            ):
                return
            self._last_frame_at[camera_id] = now
            try:
                image_data = base64.b64decode(
                    payload.get('frame', ''),
                    validate=True,
                )
            except (ValueError, TypeError):
                return
            image = QImage.fromData(image_data)
            if image.isNull():
                return
            payload['frame'] = image
        self.message_received.emit(payload)

    def _on_error(self, _socket, error):
        self._is_connected = False
        logger.warning('%s WebSocket failed: %s', self.path, error)
        self.connection_changed.emit(False, str(error))

    def _on_close(self, _socket, status, message):
        self._is_connected = False
        detail = 'WebSocket closed'
        if status is not None:
            detail += f' (code {status})'
        if message:
            detail += f': {message}'
        logger.info('%s %s', self.path, detail)
        self.connection_changed.emit(False, detail)

