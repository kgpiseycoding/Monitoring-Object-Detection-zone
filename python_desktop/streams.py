import json
import time
from urllib.parse import urlsplit, urlunsplit

from PySide6.QtCore import QThread, Signal
from websocket import WebSocketApp


_MONITORING_FRAME_MIN_INTERVAL_SECONDS = 0.04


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
        self.connection_changed.emit(True, '')

    def _on_message(self, _socket, message):
        try:
            payload = json.loads(message)
        except (TypeError, json.JSONDecodeError):
            return
        if not isinstance(payload, dict):
            return
        if self.path == '/ws/monitoring' and payload.get('type') == 'frame':
            camera_id = payload.get('camera_id')
            now = time.monotonic()
            if (
                now - self._last_frame_at.get(camera_id, 0)
                < _MONITORING_FRAME_MIN_INTERVAL_SECONDS
            ):
                return
            self._last_frame_at[camera_id] = now
        self.message_received.emit(payload)

    def _on_error(self, _socket, error):
        self.connection_changed.emit(False, str(error))

    def _on_close(self, _socket, _status, _message):
        self.connection_changed.emit(False, 'Stream disconnected.')

