import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from python_desktop.window import MainWindow


class _FakeStream(QObject):
    message_received = Signal(dict)
    connection_changed = Signal(bool, str)

    def __init__(self, _base_url, _path, parent=None):
        super().__init__(parent)

    def start(self):
        pass

    def isRunning(self):
        return False

    def stop(self):
        pass


class _FakeApi:
    base_url = 'http://127.0.0.1:8000'

    def load_dashboard(self):
        return {
            'cameras': [{
                'id': 1,
                'name': 'Test camera',
                'camera_type': 'usb',
                'source_url': '0',
                'status': 'disconnected',
            }],
            'zones': [{
                'id': 2,
                'camera_id': 1,
                'name': 'Entry',
                'zone_type': 'rectangle',
                'coordinates': [0.1, 0.1, 0.8, 0.8],
                'selected_categories': [],
                'enabled': True,
                'telegram_enabled': False,
            }],
            'events': [{
                'id': 3,
                'object_name': 'person',
                'event_type': 'ENTER',
                'camera_name': 'Test camera',
                'zone_name': 'Entry',
                'timestamp': '2026-01-01T00:00:00',
                'confidence': 0.9,
            }],
            'statistics': {'total_cameras': 1, 'active_cameras': 0},
            'settings': {
                'alert_notifications': True,
                'restricted_zone_protection': True,
                'confidence_threshold': 0.35,
                'telegram_configured': False,
                'telegram_chat_id': '',
            },
        }

    def close(self):
        pass


class DesktopWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_window_builds_all_nine_navigation_pages(self):
        with patch(
            'python_desktop.window.ApiClient',
            return_value=_FakeApi(),
        ):
            with patch('python_desktop.window.JsonWebSocketThread', _FakeStream):
                window = MainWindow('http://127.0.0.1:8000')
                self.assertEqual(window.pages.count(), 9)
                self.assertEqual(window.navigation.count(), 9)
                self.assertEqual(window.camera_page.table.rowCount(), 1)
                self.assertEqual(window.events_page.table.rowCount(), 1)
                window.refresh_data(silent=True)
                window.close()
                self.application.processEvents()


if __name__ == '__main__':
    unittest.main()
