import os
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QBuffer, QDate, QIODevice, QObject, Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from python_desktop.pages import (
    CameraDialog,
    CamerasPage,
    EventsPage,
    LivePage,
    StatisticsPage,
    ZonesPage,
    _is_simple_polygon,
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
        self.load_thread_ident = threading.get_ident()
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

    def test_polygon_validation_rejects_crossings_and_accepts_rectangle(self):
        self.assertTrue(_is_simple_polygon([
            0.1, 0.1,
            0.9, 0.1,
            0.9, 0.9,
            0.1, 0.9,
        ]))
        self.assertFalse(_is_simple_polygon([
            0.1, 0.1,
            0.9, 0.9,
            0.1, 0.9,
            0.9, 0.1,
        ]))
        self.assertFalse(_is_simple_polygon([
            0.1, 0.1,
            0.9, 0.1,
            0.9, 0.1,
            0.9, 0.9,
            0.1, 0.9,
        ]))

    def test_existing_self_crossing_zone_is_marked_for_redrawing(self):
        page = ZonesPage(_FakeApi(), lambda: None)
        page.set_data(
            [{'id': 1, 'name': 'Front', 'status': 'connected'}],
            [{
                'id': 2,
                'camera_id': 1,
                'name': 'Door',
                'zone_type': 'polygon',
                'coordinates': [
                    0.1, 0.1,
                    0.9, 0.9,
                    0.1, 0.9,
                    0.9, 0.1,
                ],
                'enabled': True,
            }],
        )

        self.assertIn('Invalid outline', page.zone_list.item(0).text())
        page.close()

    def test_window_shows_only_implemented_navigation_pages(self):
        with patch(
            'python_desktop.window.ApiClient',
            return_value=_FakeApi(),
        ):
            with patch('python_desktop.window.JsonWebSocketThread', _FakeStream):
                window = MainWindow('http://127.0.0.1:8000')
                deadline = time.monotonic() + 2
                while (
                    window._dashboard_refresh_thread is not None
                    and time.monotonic() < deadline
                ):
                    self.application.processEvents()
                    time.sleep(0.01)
                self.application.processEvents()
                self.assertEqual(window.pages.count(), 7)
                self.assertNotEqual(
                    window.api.load_thread_ident,
                    threading.get_ident(),
                )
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
                self.assertEqual(window.events_page.table.rowCount(), 0)
                with patch('python_desktop.window.base64.b64decode') as decode:
                    window._on_monitoring_message({
                        'type': 'frame',
                        'camera_id': 1,
                        'frame': 'base64-frame',
                    })
                    decode.assert_not_called()
                window.navigation.setCurrentRow(4)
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
        self.assertEqual(play_button.maximumSize().width(), 56)
        self.assertLess(
            play_button.maximumSize().height(),
            page.table.verticalHeader().defaultSectionSize(),
        )
        play_button.click()
        self.assertEqual(played_events, [video_event])
        self.assertEqual(page.table.item(1, 7).text(), 'Same clip')
        self.assertEqual(page.table.item(2, 7).text(), 'Recording...')
        page.close()

    def test_events_page_filters_by_object_camera_zone_and_event_type(self):
        opened_events = []
        page = EventsPage(_FakeApi(), opened_events.append, lambda: None)
        page.set_events([
            {
                'id': 1,
                'object_name': 'person',
                'event_type': 'ENTER',
                'camera_name': 'Front',
                'zone_id': 7,
                'zone_name': 'Entrance',
            },
            {
                'id': 2,
                'object_name': 'car',
                'event_type': 'ENTER',
                'camera_name': 'Front',
                'zone_id': 7,
                'zone_name': 'Entrance',
            },
            {
                'id': 3,
                'object_name': 'person',
                'event_type': 'EXIT',
                'camera_name': 'Back',
                'zone_id': 8,
                'zone_name': 'Loading',
            },
            {
                'id': 4,
                'object_name': 'person',
                'event_type': 'ENTER',
                'camera_name': 'Front',
                'zone_id': 8,
                'zone_name': 'Entrance',
            },
        ])

        page.object_filter.setCurrentIndex(page.object_filter.findData('person'))
        page.camera_filter.setCurrentIndex(page.camera_filter.findData('Front'))
        page.zone_filter.setCurrentIndex(page.zone_filter.findData(7))
        page.event_type_filter.setCurrentIndex(
            page.event_type_filter.findData('ENTER'),
        )

        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.visible_events[0]['id'], 1)
        self.assertTrue(page.event_count.text().startswith(
            'Showing 1 of 4 events'
        ))
        self.assertIn('Showing 1 of 4 events', page.event_count.text())
        page._open_row(0, 0)
        self.assertEqual(opened_events, [page.visible_events[0]])
        page.close()

    def test_events_page_can_filter_legacy_events_without_a_zone(self):
        page = EventsPage(_FakeApi(), lambda _event: None, lambda: None)
        page.set_events([
            {
                'id': 30,
                'object_name': 'cat',
                'event_type': 'ENTER',
                'camera_name': 'Front',
                'zone_id': None,
                'zone_name': None,
            },
            {
                'id': 31,
                'object_name': 'person',
                'event_type': 'ENTER',
                'camera_name': 'Front',
                'zone_id': 7,
                'zone_name': 'Entrance',
            },
        ])

        page.zone_filter.setCurrentIndex(
            page.zone_filter.findData(EventsPage._NO_ZONE_FILTER),
        )

        self.assertEqual([event['id'] for event in page.visible_events], [30])
        self.assertTrue(page.event_count.text().startswith(
            'Showing 1 of 2 events'
        ))
        page.close()

    def test_events_page_filters_by_specific_date(self):
        page = EventsPage(_FakeApi(), lambda _event: None, lambda: None)
        now = datetime.now()
        yesterday = now - timedelta(days=1)
        page.set_events([
            {'id': 40, 'object_name': 'person', 'event_type': 'ENTER',
             'camera_name': 'Front', 'zone_id': 1, 'timestamp':
             now.isoformat()},
            {'id': 41, 'object_name': 'person', 'event_type': 'ENTER',
             'camera_name': 'Front', 'zone_id': 1, 'timestamp':
             yesterday.isoformat()},
        ])

        page.date_filter.setCurrentIndex(page.date_filter.findData('specific'))
        page.date_edit.setDate(
            QDate(now.year, now.month, now.day)
        )
        self.assertEqual([event['id'] for event in page.visible_events], [40])
        self.assertIn('Date:', page.event_count.text())
        page.close()

    def test_event_filter_rebinds_video_buttons_to_visible_camera(self):
        played_events = []
        page = EventsPage(
            _FakeApi(),
            lambda _event: None,
            lambda: None,
            play_event=played_events.append,
        )
        page.set_events([
            {
                'id': 20,
                'object_name': 'person',
                'event_type': 'EXIT',
                'camera_name': 'Secondary Camera',
                'video_path': 'secondary.mp4',
            },
            {
                'id': 21,
                'object_name': 'chair',
                'event_type': 'ENTER',
                'camera_name': 'mac',
                'video_path': None,
            },
        ])

        page.camera_filter.setCurrentIndex(page.camera_filter.findData('mac'))

        self.assertIsNone(page.table.cellWidget(0, 7))
        self.assertEqual(page.table.item(0, 7).text(), 'Recording...')
        page.close()

    def test_events_without_zone_are_labeled_as_legacy(self):
        page = EventsPage(_FakeApi(), lambda _event: None, lambda: None)
        page.set_events([{
            'id': 30,
            'object_name': 'cat',
            'event_type': 'ENTER',
            'camera_name': 'Front',
            'zone_name': None,
        }])

        self.assertEqual(page.table.item(0, 4).text(), 'No zone (legacy)')
        page.close()

    def test_event_updates_keep_newest_first_without_promoting_old_entries(self):
        with patch(
            'python_desktop.window.ApiClient',
            return_value=_FakeApi(),
        ):
            with patch('python_desktop.window.JsonWebSocketThread', _FakeStream):
                window = MainWindow('http://127.0.0.1:8000')
                window.events = []
                window._on_event_message({
                    'id': 40,
                    'timestamp': '2026-01-01T00:00:02',
                })
                window._on_event_message({
                    'id': 41,
                    'timestamp': '2026-01-01T00:00:03',
                })
                window._on_event_message({
                    'id': 40,
                    'timestamp': '2026-01-01T00:00:02',
                    'video_path': 'completed.mp4',
                })

                self.assertEqual(
                    [event['id'] for event in window.events],
                    [41, 40],
                )
                window.close()
                self.application.processEvents()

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

    def test_live_page_scrolls_all_events_with_lazy_snapshot_images(self):
        image = QImage(60, 40, QImage.Format.Format_RGB32)
        image.fill(0xFF336699)
        image_buffer = QBuffer()
        image_buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(image_buffer, 'PNG')
        snapshot_bytes = bytes(image_buffer.data())

        class _SnapshotApi:
            base_url = 'http://localhost'

            def __init__(self):
                self.requested_ids = []

            def snapshot(self, event_id):
                self.requested_ids.append(event_id)
                return snapshot_bytes

        api = _SnapshotApi()
        opened_events = []
        page = LivePage(opened_events.append, lambda: None, api=api)
        page.resize(1000, 700)
        events = [
            {
                'id': event_id,
                'object_name': 'person',
                'event_type': 'ENTER',
                'camera_name': 'Entrance camera',
                'timestamp': '2026-12-10T12:00:00',
                'snapshot_path': f'event_{event_id}.jpg',
            }
            for event_id in range(100, 0, -1)
        ]

        page.set_events(events)
        page.show()

        self.assertEqual(
            page.content_splitter.orientation(),
            Qt.Orientation.Vertical,
        )
        self.assertEqual(page.events.count(), 100)
        self.assertEqual(page.events_summary.text(), 'All 100 events')
        self.assertEqual(
            page.events.item(0).text(),
            '12:00:00  |  Person ENTER  |  Entrance camera  |  #100',
        )
        self.application.processEvents()
        self.assertIn(100, api.requested_ids)
        self.assertLess(len(api.requested_ids), len(events))
        self.assertFalse(page.events.item(0).icon().isNull())
        page.events.verticalScrollBar().setValue(
            page.events.verticalScrollBar().maximum()
        )
        self.application.processEvents()
        self.assertIn(1, api.requested_ids)
        page.set_events(events)
        self.application.processEvents()
        self.assertEqual(len(api.requested_ids), len(set(api.requested_ids)))
        page.events.itemDoubleClicked.emit(page.events.item(0))
        self.assertEqual(opened_events, [events[0]])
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
