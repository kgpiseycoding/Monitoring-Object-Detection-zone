import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QBuffer, QIODevice, QObject, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from python_desktop.pages import (
    CameraDialog,
    CamerasPage,
    EventsPage,
    LivePage,
    StatisticsPage,
    ZonesPage,
)
from python_desktop.widgets import (
    APP_STYLESHEET,
    EventDetailsDialog,
    SnapshotPreviewDialog,
)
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

    def test_window_shows_only_implemented_navigation_pages(self):
        with patch(
            'python_desktop.window.ApiClient',
            return_value=_FakeApi(),
        ):
            with patch('python_desktop.window.JsonWebSocketThread', _FakeStream):
                window = MainWindow('http://127.0.0.1:8000')
                self.assertEqual(window.pages.count(), 7)
                self.assertEqual(
                    [window.navigation.item(index).text() for index in range(
                        window.navigation.count()
                    )],
                    [
                        'Dashboard',
                        'Live Monitoring',
                        'Camera Management',
                        'Detection Zones',
                        'Detection Events',
                        'Object Statistics',
                        'Settings',
                    ],
                )
                self.assertEqual(window.camera_page.table.rowCount(), 1)
                self.assertEqual(window.events_page.table.rowCount(), 1)
                window.refresh_data(silent=True)
                window.close()
                self.application.processEvents()

    def test_statistics_labels_missing_camera_names_as_unknown(self):
        page = StatisticsPage(lambda: None)
        page.set_data(
            {},
            [{
                'object_name': 'person',
                'camera_name': None,
                'event_type': 'ENTER',
            }],
        )

        camera_row = page.cameras_breakdown.rows.itemAt(0).widget()
        self.assertEqual(camera_row.findChild(QLabel).text(), 'Unknown camera')
        self.assertEqual(page.entries.text(), 'Entries: 1')
        page.close()

    def test_statistics_show_entries_and_exits_per_zone(self):
        page = StatisticsPage(lambda: None)
        page.set_data(
            {},
            [
                {'zone_name': 'Gate', 'event_type': 'ENTER'},
                {'zone_name': 'Gate', 'event_type': 'ENTER'},
                {'zone_name': 'Gate', 'event_type': 'EXIT'},
            ],
        )

        labels = [
            label.text()
            for label in page.zone_flow_breakdown.findChildren(QLabel)
        ]
        self.assertIn('Gate', labels)
        self.assertIn('IN: 2', labels)
        self.assertIn('OUT: 1', labels)
        page.close()

    def test_events_video_column_has_one_click_play_and_recording_status(self):
        played_events = []
        page = EventsPage(
            _FakeApi(),
            lambda _event: None,
            lambda: None,
            play_event=played_events.append,
        )
        video_event = {'id': 12, 'event_type': 'EXIT', 'video_path': 'visit_12.mp4'}
        page.set_events([
            video_event,
            {'id': 14, 'event_type': 'ENTER', 'video_path': 'visit_12.mp4'},
            {'id': 13, 'event_type': 'ENTER', 'video_path': None},
        ])

        play_button = page.table.cellWidget(0, 7)
        self.assertEqual(play_button.text(), 'Play')
        play_button.click()
        self.assertEqual(played_events, [video_event])
        self.assertEqual(page.table.item(1, 7).text(), 'Same clip')
        self.assertEqual(page.table.item(2, 7).text(), 'Recording...')
        page.close()

    def test_event_details_can_open_an_enlarged_snapshot(self):
        image = QImage(160, 120, QImage.Format.Format_RGB32)
        image.fill(0xFFFFFFFF)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, 'PNG')
        image_bytes = bytes(buffer.data())
        buffer.close()

        class _SnapshotApi:
            def snapshot(self, event_id):
                return image_bytes if event_id == 15 else b''

        dialog = EventDetailsDialog(
            {'id': 15, 'object_name': 'person', 'event_type': 'EXIT'},
            _SnapshotApi(),
        )
        self.assertTrue(dialog.view_snapshot_button.isEnabled())
        with patch('python_desktop.widgets.SnapshotPreviewDialog') as preview:
            dialog.view_snapshot_button.click()

        preview.assert_called_once_with(dialog.snapshot_pixmap, dialog)
        preview.return_value.exec.assert_called_once_with()

        viewer = SnapshotPreviewDialog(dialog.snapshot_pixmap)
        viewer.resize(700, 500)
        viewer.show()
        self.application.processEvents()
        self.assertGreater(viewer.image.pixmap().width(), image.width())
        viewer.close()
        dialog.close()

    def test_camera_dialog_shows_full_camera_type_options(self):
        dialog = CameraDialog()
        self.assertGreaterEqual(dialog.minimumWidth(), 420)
        self.assertGreaterEqual(dialog.kind.minimumWidth(), 180)
        self.assertGreaterEqual(dialog.kind.view().minimumWidth(), 180)
        dialog.close()

    def test_live_camera_frame_grows_for_single_view_layout(self):
        page = LivePage(lambda _event: None, lambda: None)
        page.set_cameras([{
            'id': 1,
            'name': 'Entrance',
            'status': 'disconnected',
        }])

        canvas = page._camera_widgets[1][4]
        self.assertEqual(canvas.minimumHeight(), 280)
        page.views.setCurrentIndex(0)
        self.assertEqual(canvas.minimumHeight(), 380)
        page.close()

    def test_camera_table_masks_password_and_keeps_action_labels_visible(self):
        page = CamerasPage(_FakeApi(), lambda: None)
        page.set_cameras([{
            'id': 4,
            'name': 'Entrance',
            'camera_type': 'rtsp',
            'source_url': 'rtsp://viewer:secret@example.com:554/live',
            'status': 'disconnected',
        }])

        source = page.table.item(0, 2)
        self.assertEqual(
            source.text(),
            'rtsp://viewer:****@example.com:554/live',
        )
        self.assertNotIn('secret', source.toolTip())
        actions = page.table.cellWidget(0, 4)
        self.assertEqual(
            [button.text() for button in actions.findChildren(QPushButton)],
            ['Connect', 'Edit', 'Delete'],
        )
        self.assertGreaterEqual(actions.minimumWidth(), 230)
        page.close()

    def test_zone_list_rows_are_tall_enough_for_action_buttons(self):
        page = ZonesPage(_FakeApi(), lambda: None)
        page.setStyleSheet(APP_STYLESHEET)
        page.set_data(
            [{
                'id': 1,
                'name': 'Entrance camera',
                'status': 'disconnected',
            }],
            [{
                'id': 2,
                'camera_id': 1,
                'name': 'Entrance',
                'enabled': True,
                'telegram_enabled': True,
            }],
        )
        page.resize(900, 600)
        page.show()
        self.application.processEvents()

        item = page.zone_list.item(0)
        controls = page.zone_list.itemWidget(item)
        buttons = controls.findChildren(QPushButton)
        self.assertGreaterEqual(item.sizeHint().height(), 48)
        self.assertEqual([button.text() for button in buttons], ['Edit', 'Delete'])
        self.assertTrue(all(button.height() >= 30 for button in buttons))
        page.close()

    def test_detection_zone_preview_and_list_can_be_resized(self):
        page = ZonesPage(_FakeApi(), lambda: None)
        page.resize(1000, 700)
        page.show()
        self.application.processEvents()

        page.content_splitter.setSizes([650, 250])
        self.application.processEvents()
        preview_width, list_width = page.content_splitter.sizes()

        self.assertIs(page.content_splitter.widget(0), page.canvas)
        self.assertGreater(preview_width, list_width)
        page.close()


if __name__ == '__main__':
    unittest.main()
