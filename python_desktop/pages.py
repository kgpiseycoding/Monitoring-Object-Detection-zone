import logging
from datetime import datetime
from math import isfinite
from urllib.parse import urlsplit, urlunsplit

from PySide6.QtCore import QDate, QPoint, QSettings, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .api_client import ApiClient
from .widgets import EventDetailsDialog, VideoCanvas


def _is_simple_polygon(coordinates):
    if not isinstance(coordinates, (list, tuple)) or len(coordinates) < 6:
        return False
    if len(coordinates) % 2:
        return False
    try:
        points = [
            (float(coordinates[index]), float(coordinates[index + 1]))
            for index in range(0, len(coordinates), 2)
        ]
    except (TypeError, ValueError):
        return False
    if any(
        not isfinite(x) or not isfinite(y)
        or not 0 <= x <= 1 or not 0 <= y <= 1
        for x, y in points
    ):
        return False
    if len(set(points)) != len(points):
        return False
    if abs(sum(
        x1 * y2 - x2 * y1
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
    )) < 1e-9:
        return False

    def orientation(first, second, third):
        return (
            (second[0] - first[0]) * (third[1] - first[1])
            - (second[1] - first[1]) * (third[0] - first[0])
        )

    def on_segment(first, second, point):
        return (
            min(first[0], second[0]) <= point[0] <= max(first[0], second[0])
            and min(first[1], second[1]) <= point[1] <= max(first[1], second[1])
        )

    def segments_intersect(first, second, third, fourth):
        epsilon = 1e-9
        first_orientation = orientation(first, second, third)
        second_orientation = orientation(first, second, fourth)
        third_orientation = orientation(third, fourth, first)
        fourth_orientation = orientation(third, fourth, second)
        if (
            (first_orientation > epsilon and second_orientation < -epsilon)
            or (first_orientation < -epsilon and second_orientation > epsilon)
        ) and (
            (third_orientation > epsilon and fourth_orientation < -epsilon)
            or (third_orientation < -epsilon and fourth_orientation > epsilon)
        ):
            return True
        return (
            abs(first_orientation) <= epsilon
            and on_segment(first, second, third)
            or abs(second_orientation) <= epsilon
            and on_segment(first, second, fourth)
            or abs(third_orientation) <= epsilon
            and on_segment(third, fourth, first)
            or abs(fourth_orientation) <= epsilon
            and on_segment(third, fourth, second)
        )

    edges = list(zip(points, points[1:] + points[:1]))
    edge_count = len(edges)
    for first_index, (first, second) in enumerate(edges):
        for second_index in range(first_index + 1, edge_count):
            if (
                second_index == first_index + 1
                or first_index == 0 and second_index == edge_count - 1
            ):
                continue
            third, fourth = edges[second_index]
            if segments_intersect(first, second, third, fourth):
                return False
    return True



COCO_CLASSES = [
    'person', 'face', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus',
    'train', 'truck', 'boat', 'traffic light', 'fire hydrant', 'stop sign',
    'parking meter', 'bench', 'bird', 'cat', 'dog', 'horse', 'sheep', 'cow',
    'elephant', 'bear', 'zebra', 'giraffe', 'backpack', 'umbrella', 'handbag',
    'tie', 'suitcase', 'frisbee', 'skis', 'snowboard', 'sports ball', 'kite',
    'baseball bat', 'baseball glove', 'skateboard', 'surfboard',
    'tennis racket', 'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon',
    'bowl', 'banana', 'apple', 'sandwich', 'orange', 'broccoli', 'carrot',
    'hot dog', 'pizza', 'donut', 'cake', 'chair', 'couch', 'potted plant',
    'bed', 'dining table', 'toilet', 'tv', 'laptop', 'mouse', 'remote',
    'keyboard', 'cell phone', 'microwave', 'oven', 'toaster', 'sink',
    'refrigerator', 'book', 'clock', 'vase', 'scissors', 'teddy bear',
    'hair drier', 'toothbrush',
]

logger = logging.getLogger(__name__)

_CAMERA_ACTION_COLUMN_WIDTH = 300
_CAMERA_ACTION_ROW_HEIGHT = 52

ZONE_COLORS = [
    '#4ADE80', '#60A5FA', '#F472B6', '#FBBF24',
    '#A78BFA', '#FB7185', '#2DD4BF', '#F97316',
]


def show_error(parent, title, error):
    QMessageBox.critical(parent, title, str(error))


def run_api_operation(
    task_manager,
    parent,
    operation,
    on_success,
    error_title,
):
    def handle_error(error):
        show_error(parent, error_title, error)

    if task_manager is None:
        try:
            result = operation()
        except Exception as error:
            handle_error(error)
        else:
            on_success(result)
        return
    task_manager.submit(operation, on_success, handle_error)


def make_button(label, callback, tooltip=None):
    button = QPushButton(label)
    if tooltip:
        button.setToolTip(tooltip)
    button.clicked.connect(callback)
    return button


def display_source_url(source):
    source = str(source or '')
    try:
        parts = urlsplit(source)
        if not parts.scheme or not parts.hostname or parts.password is None:
            return source
        hostname = parts.hostname
        if ':' in hostname and not hostname.startswith('['):
            hostname = f'[{hostname}]'
        if parts.port:
            hostname = f'{hostname}:{parts.port}'
        username = parts.username
        credentials = f'{username}:****@' if username else '****@'
        return urlunsplit((
            parts.scheme,
            f'{credentials}{hostname}',
            parts.path,
            parts.query,
            parts.fragment,
        ))
    except ValueError:
        return source


class DashboardPage(QWidget):
    def __init__(self, refresh, open_event, parent=None):
        super().__init__(parent)
        self.refresh = refresh
        self.open_event = open_event
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel('Overview')
        title.setStyleSheet('font-size: 24px; font-weight: 700;')
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(make_button('Refresh', self.refresh, 'Refresh dashboard data'))
        layout.addLayout(header)
        self.metrics = QGridLayout()
        layout.addLayout(self.metrics)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.recent = QListWidget()
        self.recent.itemDoubleClicked.connect(self._open_selected)
        layout.addWidget(QLabel('Latest Activity'))
        layout.addWidget(self.recent, 1)

    def set_data(self, stats, events):
        if (
            getattr(self, '_rendered_data', None)
            == (stats, events)
        ):
            return
        self._rendered_data = (dict(stats), list(events))
        while self.metrics.count():
            item = self.metrics.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        labels = [
            ('Total Cameras', 'total_cameras'),
            ('Active Cameras', 'active_cameras'),
            ('Disconnected', 'disconnected_cameras'),
            ('Total Alerts', 'total_alerts'),
            ('People Detected', 'people_detected'),
            ('Vehicles Detected', 'vehicles_detected'),
            ('Detection Zones', 'active_zones'),
        ]
        for index, (title, key) in enumerate(labels):
            card = QFrame()
            card.setStyleSheet(
                'QFrame {background:#111b2e;border:1px solid #263449;'
                'border-radius:10px;}'
            )
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 14, 16, 14)
            card_layout.addWidget(QLabel(title))
            value = QLabel(str(stats.get(key, 0)))
            value.setStyleSheet(
                'font-size:26px;font-weight:800;color:#60a5fa;'
                'margin-top:4px;'
            )
            card_layout.addWidget(value)
            self.metrics.addWidget(card, index // 4, index % 4)
        self.summary.setText(
            f"Objects detected: {stats.get('total_detected_objects', 0)}"
            f"     Active alerts: {stats.get('total_alerts', 0)}"
        )
        self.recent.clear()
        for event in events[:3]:
            item = QListWidgetItem(
                f"{event.get('object_name')} {event.get('event_type')} at "
                f"{event.get('camera_name')} ({event.get('timestamp')})"
            )
            item.setData(Qt.ItemDataRole.UserRole, event)
            self.recent.addItem(item)

    def _open_selected(self, item):
        self.open_event(item.data(Qt.ItemDataRole.UserRole))


class CameraDialog(QDialog):
    def __init__(self, camera=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Edit Camera' if camera else 'Add Camera')
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.name = QLineEdit((camera or {}).get('name', ''))
        self.source = QLineEdit((camera or {}).get('source_url', ''))
        self.kind = QComboBox()
        self.kind.addItems(['rtsp', 'usb', 'file'])
        self.kind.setCurrentText((camera or {}).get('camera_type', 'rtsp'))
        self.kind.setMinimumWidth(180)
        self.kind.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        self.kind.view().setMinimumWidth(180)
        form.addRow('Camera name', self.name)
        form.addRow('Source URL / camera index', self.source)
        form.addRow('Camera type', self.kind)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return {
            'name': self.name.text().strip(),
            'source_url': self.source.text().strip(),
            'camera_type': self.kind.currentText(),
        }

    def accept(self):
        values = self.values()
        if not values['name'] or not values['source_url']:
            QMessageBox.warning(self, 'Missing information', 'Enter a camera name and source.')
            return
        super().accept()


class CamerasPage(QWidget):
    def __init__(self, api, refresh, parent=None, api_tasks=None):
        super().__init__(parent)
        self.api = api
        self.api_tasks = api_tasks
        self.refresh = refresh
        self.cameras = []
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel('Camera Management')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(make_button('Refresh', refresh, 'Refresh cameras'))
        header.addWidget(make_button('Add Camera', self.add_camera))
        layout.addLayout(header)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(['Name', 'Type', 'Source', 'Status', 'Actions'])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(4, _CAMERA_ACTION_COLUMN_WIDTH)
        header.setStretchLastSection(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(
            _CAMERA_ACTION_ROW_HEIGHT,
        )
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.table, 1)

    def set_cameras(self, cameras):
        cameras = list(cameras)
        if cameras == self.cameras:
            return
        self.cameras = cameras
        self.table.setRowCount(len(cameras))
        for row, camera in enumerate(cameras):
            for column, key in enumerate(('name', 'camera_type', 'source_url', 'status')):
                value = (
                    display_source_url(camera.get(key))
                    if key == 'source_url'
                    else str(camera.get(key) or '')
                )
                item = QTableWidgetItem(value)
                if key == 'source_url':
                    item.setToolTip(value)
                self.table.setItem(row, column, item)
            actions = QWidget()
            buttons = QHBoxLayout(actions)
            buttons.setContentsMargins(4, 0, 4, 0)
            buttons.setSpacing(4)
            connected = camera.get('status') == 'connected'
            action_buttons = (
                make_button(
                    'Disconnect' if connected else 'Connect',
                    lambda checked=False, item=camera: self.toggle(item),
                    f"{'Disconnect' if connected else 'Connect'} this camera",
                ),
                make_button(
                    'Edit',
                    lambda checked=False, item=camera: self.edit_camera(item),
                    'Edit camera settings',
                ),
                make_button(
                    'Delete',
                    lambda checked=False, item=camera: self.delete_camera(item),
                    'Delete this camera and its zones',
                ),
            )
            for button in action_buttons:
                button.setStyleSheet(
                    'QPushButton { min-height: 24px; padding: 2px 3px; '
                    'font-size: 10px; }'
                )
                buttons.addWidget(button)
            buttons.addStretch(1)
            self.table.setCellWidget(row, 4, actions)

    def add_camera(self):
        dialog = CameraDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.post('/api/cameras', values),
            lambda _result: self.refresh(),
            'Could not add camera',
        )

    def edit_camera(self, camera):
        dialog = CameraDialog(camera, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.put(
                f"/api/cameras/{camera['id']}",
                values,
            ),
            lambda _result: self.refresh(),
            'Could not update camera',
        )

    def delete_camera(self, camera):
        answer = QMessageBox.question(
            self,
            'Delete camera',
            f"Delete camera '{camera['name']}' and its zones?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.delete(f"/api/cameras/{camera['id']}"),
            lambda _result: self.refresh(),
            'Could not delete camera',
        )

    def toggle(self, camera):
        action = 'disconnect' if camera.get('status') == 'connected' else 'connect'
        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.post(
                f"/api/cameras/{camera['id']}/{action}",
            ),
            lambda _result: self.refresh(),
            'Camera operation failed',
        )


class EventsPage(QWidget):
    _NO_ZONE_FILTER = 'no-zone'

    def __init__(self, api, open_event, refresh, parent=None, play_event=None):
        super().__init__(parent)
        self.api = api
        self.open_event = open_event
        self.play_event = play_event or open_event
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel('Detection Events')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(make_button('Refresh', refresh, 'Refresh events'))
        layout.addLayout(header)
        filter_panel = QFrame()
        filter_panel.setStyleSheet(
            'QFrame {background:#101827;border:1px solid #263449;'
            'border-radius:10px;}'
        )
        filters = QGridLayout(filter_panel)
        filters.setContentsMargins(14, 12, 14, 12)
        filters.setHorizontalSpacing(10)
        filters.setVerticalSpacing(8)

        self.object_filter = QComboBox()
        self.object_filter.addItem('All objects', None)
        self.object_filter.setMinimumWidth(140)
        self.camera_filter = QComboBox()
        self.camera_filter.addItem('All cameras', None)
        self.camera_filter.setMinimumWidth(160)
        self.zone_filter = QComboBox()
        self.zone_filter.addItem('All zones', None)
        self.zone_filter.setMinimumWidth(160)
        self.event_type_filter = QComboBox()
        self.event_type_filter.addItem('All events', None)
        self.event_type_filter.setMinimumWidth(130)
        self.date_filter = QComboBox()
        self.date_filter.addItem('All dates', 'all')
        self.date_filter.addItem('Specific date', 'specific')
        self.date_filter.setMinimumWidth(110)
        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat('yyyy-MM-dd')
        self.date_edit.setMinimumWidth(130)
        self.date_edit.setVisible(False)

        filters.addWidget(QLabel('Object'), 0, 0)
        filters.addWidget(self.object_filter, 1, 0)
        filters.addWidget(QLabel('Camera'), 0, 1)
        filters.addWidget(self.camera_filter, 1, 1)
        filters.addWidget(QLabel('Zone'), 0, 2)
        filters.addWidget(self.zone_filter, 1, 2)
        filters.addWidget(QLabel('Event'), 0, 3)
        filters.addWidget(self.event_type_filter, 1, 3)
        filters.addWidget(QLabel('Date'), 0, 4)
        filters.addWidget(self.date_filter, 1, 4)
        filters.addWidget(self.date_edit, 1, 5)
        filters.addWidget(make_button(
            'Clear',
            self.clear_filters,
            'Clear all event filters',
        ), 1, 6)

        self.event_count = QLabel('Showing 0 of 0 events')
        self.event_count.setStyleSheet(
            'color:#94a3b8;font-size:12px;font-weight:600;'
        )
        filters.addWidget(self.event_count, 0, 6)
        for column in range(6):
            filters.setColumnStretch(column, 1)
        layout.addWidget(filter_panel)
        self.object_filter.currentIndexChanged.connect(self._render_events)
        self.camera_filter.currentIndexChanged.connect(self._render_events)
        self.zone_filter.currentIndexChanged.connect(self._render_events)
        self.event_type_filter.currentIndexChanged.connect(self._render_events)
        self.date_filter.currentIndexChanged.connect(self._render_events)
        self.date_filter.currentIndexChanged.connect(self._date_filter_changed)
        self.date_edit.dateChanged.connect(self._render_events)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                'ID', 'Object', 'Event', 'Camera', 'Zone', 'Time',
                'Confidence', 'Video',
            ],
        )
        header = self.table.horizontalHeader()
        for column in range(5):
            header.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setWordWrap(False)
        self.table.cellDoubleClicked.connect(self._open_row)
        layout.addWidget(self.table, 1)
        self.events = []
        self.visible_events = []

    def set_events(self, events):
        events = list(events)
        if events == self.events:
            return
        self.events = events
        self._set_filter_options(
            self.object_filter,
            'All objects',
            sorted({
                str(event.get('object_name') or 'Unknown object')
                for event in self.events
            }, key=str.casefold),
        )
        self._set_filter_options(
            self.camera_filter,
            'All cameras',
            sorted({
                str(event.get('camera_name') or 'Unknown camera')
                for event in self.events
            }, key=str.casefold),
        )
        zone_options = {}
        for event in self.events:
            zone_id = event.get('zone_id')
            if zone_id is None:
                zone_options[self._NO_ZONE_FILTER] = (
                    'No zone (legacy)',
                    self._NO_ZONE_FILTER,
                )
                continue
            zone_name = event.get('zone_name') or f'Zone {zone_id}'
            camera_name = event.get('camera_name')
            label = (
                f'{zone_name} · {camera_name} (#{zone_id})'
                if camera_name
                else f'{zone_name} (#{zone_id})'
            )
            zone_options[zone_id] = (label, zone_id)
        self._set_filter_options(
            self.zone_filter,
            'All zones',
            sorted(
                zone_options.values(),
                key=lambda option: option[0].casefold(),
            ),
        )
        self._set_filter_options(
            self.event_type_filter,
            'All events',
            sorted({
                str(event.get('event_type') or '').upper()
                for event in self.events
                if event.get('event_type')
            }),
        )
        self._render_events()

    @staticmethod
    def _set_filter_options(combo, all_label, values):
        selected = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(all_label, None)
        for value in values:
            if isinstance(value, tuple):
                combo.addItem(*value)
            else:
                combo.addItem(value, value)
        selected_index = combo.findData(selected) if selected is not None else 0
        combo.setCurrentIndex(max(0, selected_index))
        combo.blockSignals(False)

    def _date_filter_changed(self, _index=None):
        specific_date = self.date_filter.currentData() == 'specific'
        self.date_edit.setVisible(specific_date)
        self._render_events()

    def clear_filters(self):
        self.object_filter.setCurrentIndex(0)
        self.camera_filter.setCurrentIndex(0)
        self.zone_filter.setCurrentIndex(0)
        self.event_type_filter.setCurrentIndex(0)
        self.date_filter.setCurrentIndex(0)

    def _render_events(self, _index=None):
        selected_object = self.object_filter.currentData()
        selected_camera = self.camera_filter.currentData()
        selected_zone = self.zone_filter.currentData()
        selected_type = self.event_type_filter.currentData()
        selected_date = self.date_filter.currentData()
        now = datetime.now().astimezone()

        def event_date_matches(event):
            if selected_date == 'all':
                return True
            timestamp = event.get('timestamp')
            if not timestamp:
                return False
            try:
                parsed = datetime.fromisoformat(str(timestamp).replace('Z', '+00:00'))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=now.tzinfo)
                event_date = parsed.astimezone(now.tzinfo).date()
            except (TypeError, ValueError):
                return False
            selected_qdate = self.date_edit.date()
            return event_date.isoformat() == (
                f'{selected_qdate.year():04d}-{selected_qdate.month():02d}-{selected_qdate.day():02d}'
            )

        self.visible_events = [
            event for event in self.events
            if (
                selected_object is None
                or str(event.get('object_name') or 'Unknown object') == selected_object
            )
            and (
                selected_camera is None
                or str(event.get('camera_name') or 'Unknown camera') == selected_camera
            )
            and (
                selected_zone is None
                or (
                    event.get('zone_id') is None
                    if selected_zone == self._NO_ZONE_FILTER
                    else event.get('zone_id') == selected_zone
                )
            )
            and (
                selected_type is None
                or str(event.get('event_type') or '').upper() == selected_type
            )
            and event_date_matches(event)
        ]
        count_text = (
            f'Showing {len(self.visible_events)} of {len(self.events)} events'
        )
        if selected_date == 'specific':
            selected_qdate = self.date_edit.date()
            count_text += (
                f' | Date: {selected_qdate.toString("yyyy-MM-dd")}'
            )
        self.event_count.setText(count_text)
        for row in range(self.table.rowCount()):
            widget = self.table.cellWidget(row, 7)
            if widget is not None:
                self.table.removeCellWidget(row, 7)
                widget.deleteLater()
        self.table.setRowCount(len(self.visible_events))
        displayed_videos = set()
        for row, event in enumerate(self.visible_events):
            values = (
                event.get('id'),
                event.get('object_name'),
                event.get('event_type'),
                event.get('camera_name'),
                event.get('zone_name') or 'No zone (legacy)',
                event.get('timestamp'),
                f"{float(event.get('confidence') or 0) * 100:.0f}%",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value)))
            video_path = event.get('video_path')
            if video_path in displayed_videos:
                item = QTableWidgetItem('Same clip')
                item.setToolTip(
                    'This event shares its zone-activity video with another row.',
                )
                self.table.setItem(row, 7, item)
            elif video_path:
                displayed_videos.add(video_path)
                play_button = make_button(
                    'Play',
                    lambda checked=False, item=event: self.play_event(item),
                    f"Play video for event {event.get('id')}",
                )
                play_button.setStyleSheet(
                    'QPushButton { min-height: 0; padding: 1px 6px; '
                    'font-size: 11px; }'
                )
                play_button.setFixedSize(56, 24)
                self.table.setCellWidget(
                    row,
                    7,
                    play_button,
                )
            elif event.get('event_type') == 'ENTER':
                item = QTableWidgetItem('Recording...')
                item.setToolTip(
                    'The clip is ready to play after the subject exits this zone.',
                )
                self.table.setItem(row, 7, item)
            else:
                self.table.setItem(row, 7, QTableWidgetItem(''))

    def _open_row(self, row, _column):
        if 0 <= row < len(self.visible_events):
            self.open_event(self.visible_events[row])


class _StatisticsBreakdown(QFrame):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName('statisticsCard')
        self.setStyleSheet(
            'QFrame#statisticsCard {background:#111b2e;'
            'border:1px solid #263449;border-radius:8px;}'
        )
        layout = QVBoxLayout(self)
        heading = QLabel(title)
        heading.setStyleSheet('font-size:15px;font-weight:600;')
        layout.addWidget(heading)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.rows_widget = QWidget()
        self.rows = QVBoxLayout(self.rows_widget)
        self.rows.setContentsMargins(2, 4, 2, 4)
        self.rows.setSpacing(12)
        self.scroll.setWidget(self.rows_widget)
        layout.addWidget(self.scroll, 1)

    def set_counts(self, counts):
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not counts:
            self.rows.addWidget(QLabel('No events recorded.'))
            self.rows.addStretch(1)
            return

        maximum = max(counts.values())
        for name, count in sorted(counts.items(), key=lambda item: -item[1]):
            row = QWidget()
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            details = QHBoxLayout()
            label = QLabel(name)
            label.setToolTip(name)
            value = QLabel(str(count))
            value.setStyleSheet('color:#94a3b8;')
            details.addWidget(label, 1)
            details.addWidget(value)
            row_layout.addLayout(details)
            bar = QProgressBar()
            bar.setRange(0, maximum)
            bar.setValue(count)
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setStyleSheet(
                'QProgressBar {background:#263449;border:0;border-radius:4px;}'
                'QProgressBar::chunk {background:#3b82f6;border-radius:4px;}'
            )
            row_layout.addWidget(bar)
            self.rows.addWidget(row)
        self.rows.addStretch(1)


class _ZoneFlowBreakdown(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName('statisticsCard')
        self.setStyleSheet(
            'QFrame#statisticsCard {background:#111b2e;'
            'border:1px solid #263449;border-radius:8px;}'
        )
        layout = QVBoxLayout(self)
        heading = QLabel('Zone entry / exit counts')
        heading.setStyleSheet('font-size:15px;font-weight:600;')
        layout.addWidget(heading)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.rows_widget = QWidget()
        self.rows = QVBoxLayout(self.rows_widget)
        self.rows.setContentsMargins(2, 4, 2, 4)
        self.rows.setSpacing(12)
        self.scroll.setWidget(self.rows_widget)
        layout.addWidget(self.scroll, 1)

    def set_events(self, events):
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        counts = {}
        for event in events:
            zone = event.get('zone_name')
            event_type = str(event.get('event_type', '')).upper()
            if zone and zone != 'Outside zones' and event_type in {'ENTER', 'EXIT'}:
                counts.setdefault(zone, {'ENTER': 0, 'EXIT': 0})[event_type] += 1

        if not counts:
            self.rows.addWidget(QLabel('No zone events recorded.'))
            self.rows.addStretch(1)
            return

        for zone, totals in sorted(counts.items()):
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            name = QLabel(zone)
            name.setToolTip(zone)
            row_layout.addWidget(name, 1)
            row_layout.addWidget(QLabel(f"IN: {totals['ENTER']}"))
            row_layout.addWidget(QLabel(f"OUT: {totals['EXIT']}"))
            self.rows.addWidget(row)
        self.rows.addStretch(1)


class StatisticsPage(QWidget):
    def __init__(self, refresh, parent=None):
        super().__init__(parent)
        self.refresh = refresh
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)
        header = QHBoxLayout()
        title = QLabel('Object Statistics')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(make_button('Refresh', refresh, 'Refresh statistics'))
        layout.addLayout(header)

        self.metrics = QGridLayout()
        self.metrics.setSpacing(12)
        self.metric_values = {}
        for index, (title, key) in enumerate([
            ('Detected objects', 'total_detected_objects'),
            ('People', 'people_detected'),
            ('Vehicles', 'vehicles_detected'),
            ('Alerts', 'total_alerts'),
        ]):
            card = QFrame()
            card.setObjectName('statisticsCard')
            card.setStyleSheet(
                'QFrame#statisticsCard {background:#111b2e;'
                'border:1px solid #263449;border-radius:8px;}'
            )
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 12, 16, 12)
            label = QLabel(title)
            label.setStyleSheet('color:#94a3b8;')
            value = QLabel('0')
            value.setStyleSheet(
                'font-size:22px;font-weight:700;color:#e5e7eb;'
            )
            card_layout.addWidget(label)
            card_layout.addWidget(value)
            self.metric_values[key] = value
            self.metrics.addWidget(card, 0, index)
        layout.addLayout(self.metrics)

        event_flow = QFrame()
        event_flow.setStyleSheet(
            'QFrame {background:#111b2e;border:1px solid #263449;'
            'border-radius:8px;}'
        )
        flow_layout = QHBoxLayout(event_flow)
        flow_layout.setContentsMargins(16, 10, 16, 10)
        flow_layout.addWidget(QLabel('Event flow'))
        flow_layout.addStretch(1)
        self.entries = QLabel('Entries: 0')
        self.exits = QLabel('Exits: 0')
        flow_layout.addWidget(self.entries)
        flow_layout.addWidget(self.exits)
        layout.addWidget(event_flow)

        breakdowns = QHBoxLayout()
        breakdowns.setSpacing(12)
        self.objects_breakdown = _StatisticsBreakdown('Events by object')
        self.cameras_breakdown = _StatisticsBreakdown('Events by camera')
        self.zone_flow_breakdown = _ZoneFlowBreakdown()
        breakdowns.addWidget(self.objects_breakdown, 1)
        breakdowns.addWidget(self.cameras_breakdown, 1)
        breakdowns.addWidget(self.zone_flow_breakdown, 1)
        layout.addLayout(breakdowns, 1)

    def set_data(self, stats, events):
        if getattr(self, '_rendered_data', None) == (stats, events):
            return
        self._rendered_data = (dict(stats), list(events))
        for key, label in self.metric_values.items():
            label.setText(str(stats.get(key, 0)))

        enters = sum(
            1 for event in events
            if str(event.get('event_type', '')).upper() == 'ENTER'
        )
        exits = sum(
            1 for event in events
            if str(event.get('event_type', '')).upper() == 'EXIT'
        )
        self.entries.setText(f'Entries: {enters}')
        self.exits.setText(f'Exits: {exits}')

        object_counts = {}
        camera_counts = {}
        for event in events:
            name = event.get('object_name') or 'Unknown object'
            camera = event.get('camera_name') or 'Unknown camera'
            object_counts[name] = object_counts.get(name, 0) + 1
            camera_counts[camera] = camera_counts.get(camera, 0) + 1
        self.objects_breakdown.set_counts(object_counts)
        self.cameras_breakdown.set_counts(camera_counts)
        self.zone_flow_breakdown.set_events(events)


class SettingsPage(QWidget):
    def __init__(self, api, save_base_url, parent=None, api_tasks=None):
        super().__init__(parent)
        self.api = api
        self.api_tasks = api_tasks
        self.save_base_url = save_base_url
        layout = QVBoxLayout(self)
        title = QLabel('Settings')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        layout.addWidget(title)
        form = QFormLayout()
        self.base_url = QLineEdit(api.base_url)
        api_row = QWidget()
        api_layout = QHBoxLayout(api_row)
        api_layout.setContentsMargins(0, 0, 0, 0)
        api_layout.addWidget(self.base_url)
        api_layout.addWidget(make_button('Save API URL', self._save_url))
        form.addRow('Backend API URL', api_row)
        self.telegram_status = QLabel()
        self.telegram_configured = False
        form.addRow('Telegram status', self.telegram_status)
        self.bot_token = QLineEdit()
        self.bot_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.bot_token.setPlaceholderText('Leave blank to keep current token')
        form.addRow('Bot token', self.bot_token)
        self.chat_id = QLineEdit()
        form.addRow('Chat ID', self.chat_id)
        telegram_buttons = QWidget()
        telegram_layout = QHBoxLayout(telegram_buttons)
        telegram_layout.setContentsMargins(0, 0, 0, 0)
        telegram_layout.addWidget(make_button('Save Telegram settings', self._save_telegram))
        telegram_layout.addWidget(make_button('Send test message', self._send_telegram_test))
        telegram_layout.addWidget(make_button('Remove credentials', self._clear_telegram))
        form.addRow('', telegram_buttons)
        self.alerts = QCheckBox('Play sound when a detection capture is recorded')
        self.protection = QCheckBox('Create events and Telegram alerts for configured zones')
        form.addRow('Alert notifications', self.alerts)
        form.addRow('Restricted zone protection', self.protection)
        self.threshold = QDoubleSpinBox()
        self.threshold.setRange(0.05, 0.95)
        self.threshold.setSingleStep(0.05)
        self.threshold.setSuffix(' confidence')
        self.threshold.valueChanged.connect(self._save_threshold)
        self._threshold_save_timer = QTimer(self)
        self._threshold_save_timer.setSingleShot(True)
        self._threshold_save_timer.timeout.connect(self._commit_threshold)
        form.addRow('Detection threshold', self.threshold)
        layout.addLayout(form)
        layout.addStretch(1)
        self.alerts.toggled.connect(
            lambda value: self._update_with_feedback(
                {'alert_notifications': value},
            ),
        )
        self.protection.toggled.connect(
            lambda value: self._update_with_feedback(
                {'restricted_zone_protection': value},
            ),
        )

    def set_data(self, settings):
        self.alerts.blockSignals(True)
        self.protection.blockSignals(True)
        self.threshold.blockSignals(True)
        self.alerts.setChecked(settings.get('alert_notifications', True))
        self.protection.setChecked(settings.get('restricted_zone_protection', True))
        self.threshold.setValue(float(settings.get('confidence_threshold', 0.35)))
        if not self.chat_id.hasFocus():
            self.chat_id.setText(settings.get('telegram_chat_id', ''))
        configured = settings.get('telegram_configured', False)
        self.telegram_configured = configured
        self.telegram_status.setText('Configured (token hidden)' if configured else 'Not configured')
        self.alerts.blockSignals(False)
        self.protection.blockSignals(False)
        self.threshold.blockSignals(False)

    def _save_url(self):
        candidate = self.base_url.text().strip().rstrip('/')
        if not candidate.startswith(('http://', 'https://')):
            show_error(
                self,
                'Could not save API URL',
                'Enter a valid HTTP or HTTPS API URL.',
            )
            return

        def check_health():
            client = ApiClient(candidate)
            try:
                health = client.get('/health')
                if health.get('status') != 'ok':
                    raise RuntimeError(
                        'Backend health check did not succeed.',
                    )
                return candidate
            finally:
                client.close()

        def save_url(checked_url):
            try:
                self.save_base_url(checked_url)
                QMessageBox.information(
                    self,
                    'Settings saved',
                    'Backend API URL saved.',
                )
            except Exception as error:
                show_error(self, 'Could not save API URL', error)

        run_api_operation(
            self.api_tasks,
            self,
            check_health,
            save_url,
            'Could not save API URL',
        )

    def _save_telegram(self):
        changes = {'telegram_chat_id': self.chat_id.text().strip()}
        token = self.bot_token.text().strip()
        if not changes['telegram_chat_id']:
            QMessageBox.warning(self, 'Chat ID required', 'Enter a Telegram chat ID.')
            return
        if not token and not self.telegram_configured:
            QMessageBox.warning(self, 'Bot token required', 'Enter a Telegram bot token.')
            return
        if token:
            changes['telegram_bot_token'] = token
        self._update(
            changes,
            self._telegram_settings_saved,
            'Could not save Telegram settings',
        )

    def _telegram_settings_saved(self):
        self.bot_token.clear()
        QMessageBox.information(
            self,
            'Settings saved',
            'Telegram settings saved.',
        )

    def _send_telegram_test(self):
        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.post('/api/telegram/test', {}),
            lambda result: QMessageBox.information(
                self,
                'Telegram test',
                result.get('detail', 'Telegram test message sent.'),
            ),
            'Telegram test failed',
        )

    def _clear_telegram(self):
        if QMessageBox.question(
            self,
            'Remove Telegram credentials',
            'Remove the configured Telegram bot token and chat ID?',
        ) != QMessageBox.StandardButton.Yes:
            return
        self._update(
            {'telegram_clear': True},
            self._telegram_credentials_cleared,
            'Could not remove Telegram credentials',
        )

    def _telegram_credentials_cleared(self):
        self.chat_id.clear()
        self.bot_token.clear()

    def _save_threshold(self, value):
        self._threshold_save_timer.start(300)

    def _update_with_feedback(self, changes):
        self._update(changes, error_title='Could not save setting')

    def _commit_threshold(self):
        self._update(
            {'confidence_threshold': self.threshold.value()},
            error_title='Could not save setting',
        )

    def _update(self, changes, on_success=None, error_title='Could not save setting'):
        def apply_settings(settings):
            self.set_data(settings)
            if on_success is not None:
                on_success()

        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.put('/api/settings', changes),
            apply_settings,
            error_title,
        )


class LivePage(QWidget):
    camera_action = Signal(dict)
    test_sound = Signal()

    def __init__(
        self,
        open_event,
        refresh,
        parent=None,
        api=None,
        api_tasks=None,
    ):
        super().__init__(parent)
        self.open_event = open_event
        self.refresh = refresh
        self.api = api
        self.api_tasks = api_tasks
        self.paused = False
        self.columns = 2
        self._snapshot_cache = {}
        self._no_snapshot_pixmap = self._make_snapshot_placeholder(
            'No snapshot'
        )
        self._snapshot_error_pixmap = self._make_snapshot_placeholder(
            'Image unavailable'
        )
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel('Live Monitoring')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        header.addWidget(title)
        header.addStretch(1)
        self.status = QLabel('Connecting to streams…')
        header.addWidget(self.status)
        self.views = QComboBox()
        self.views.addItems([
            '1 column',
            '2 columns',
            '3 columns',
            '4 columns',
        ])
        self.views.setCurrentIndex(1)
        self.views.currentIndexChanged.connect(self._set_columns)
        header.addWidget(self.views)
        self.pause_button = QPushButton('Pause')
        self.pause_button.setCheckable(True)
        self.pause_button.toggled.connect(self._set_paused)
        header.addWidget(self.pause_button)
        header.addWidget(make_button('Test Sound', self.test_sound.emit))
        header.addWidget(make_button('Refresh', self.refresh, 'Refresh cameras'))
        layout.addLayout(header)

        self.content_splitter = QSplitter(Qt.Orientation.Vertical)
        self.content_splitter.setChildrenCollapsible(False)
        self.video_area = QScrollArea()
        self.video_area.setWidgetResizable(True)
        self.video_area.setMinimumHeight(220)
        self.video_widget = QWidget()
        self.video_grid = QGridLayout(self.video_widget)
        self.video_grid.setContentsMargins(2, 2, 2, 2)
        self.video_grid.setSpacing(12)
        self.video_area.setWidget(self.video_widget)
        self.content_splitter.addWidget(self.video_area)

        events_panel = QFrame()
        events_panel.setStyleSheet(
            'QFrame {background:#101827;border:1px solid #263449;'
            'border-radius:10px;}'
        )
        events_layout = QVBoxLayout(events_panel)
        events_layout.setContentsMargins(12, 8, 12, 10)
        events_layout.setSpacing(6)
        events_header = QHBoxLayout()
        events_title = QLabel('Recent activity')
        events_title.setStyleSheet('font-size:14px;font-weight:700;')
        events_header.addWidget(events_title)
        events_header.addStretch(1)
        self.events_summary = QLabel('0 events')
        self.events_summary.setStyleSheet('color:#94a3b8;font-size:12px;')
        events_header.addWidget(self.events_summary)
        events_layout.addLayout(events_header)
        self.events = QListWidget()
        self.events.setObjectName('liveEvents')
        self.events.setIconSize(QSize(40, 28))
        self.events.setWordWrap(False)
        self.events.setVerticalScrollMode(
            QListWidget.ScrollMode.ScrollPerPixel
        )
        self.events.verticalScrollBar().valueChanged.connect(
            self._schedule_visible_snapshot_load
        )
        self.events.itemDoubleClicked.connect(
            lambda item: self.open_event(item.data(Qt.ItemDataRole.UserRole)),
        )
        events_layout.addWidget(self.events)
        self.content_splitter.addWidget(events_panel)
        self.content_splitter.setHandleWidth(6)
        self.content_splitter.setStyleSheet(
            'QSplitter::handle {background:#263449;}'
            'QSplitter::handle:hover {background:#60a5fa;}'
        )
        self.content_splitter.setStretchFactor(0, 4)
        self.content_splitter.setStretchFactor(1, 1)
        self.content_splitter.setSizes([390, 240])
        layout.addWidget(self.content_splitter, 1)
        self._camera_widgets = {}
        self._cameras = []
        self._event_items_by_id = {}
        self._empty_events_item = None
        self._snapshot_update_scheduled = False
        self._snapshot_loaded_role = int(Qt.ItemDataRole.UserRole) + 1

    def set_cameras(self, cameras):
        self._cameras = list(cameras)
        ids = {camera['id'] for camera in cameras}
        for camera_id in set(self._camera_widgets) - ids:
            wrapper = self._camera_widgets.pop(camera_id)
            wrapper.deleteLater()
        for index, camera in enumerate(cameras):
            camera_id = camera['id']
            if camera_id not in self._camera_widgets:
                wrapper = QFrame()
                wrapper.setObjectName('cameraCard')
                wrapper.setStyleSheet(
                    'QFrame#cameraCard {background:#101827;'
                    'border:1px solid #263449;border-radius:10px;}'
                )
                card_layout = QVBoxLayout(wrapper)
                card_layout.setContentsMargins(10, 8, 10, 8)
                card_layout.setSpacing(6)
                header = QHBoxLayout()
                name = QLabel(camera['name'])
                name.setStyleSheet('font-weight:700;')
                header.addWidget(name)
                state = QLabel(camera.get('status', 'offline').upper())
                state.setStyleSheet('color:#94a3b8;font-size:11px;')
                header.addWidget(state)
                header.addStretch(1)
                button = make_button(
                    'Stop' if camera.get('status') == 'connected' else 'Start',
                    lambda checked=False, item=camera: self.camera_action.emit(item),
                )
                header.addWidget(button)
                canvas = VideoCanvas()
                canvas.setMinimumHeight(self._canvas_minimum_height())
                count = QLabel('0 objects')
                count.setStyleSheet('color:#94a3b8;')
                card_layout.addLayout(header)
                card_layout.addWidget(canvas)
                card_layout.addWidget(count)
                self._camera_widgets[camera_id] = (
                    wrapper,
                    name,
                    state,
                    button,
                    canvas,
                    count,
                )
            wrapper, name, state, button, canvas, count = self._camera_widgets[camera_id]
            name.setText(camera['name'])
            state.setText(camera.get('status', 'offline').upper())
            button.setText('Stop' if camera.get('status') == 'connected' else 'Start')
            button.clicked.disconnect()
            button.clicked.connect(lambda checked=False, item=camera: self.camera_action.emit(item))
            self.video_grid.addWidget(wrapper, index // self.columns, index % self.columns)

    def _set_columns(self, index):
        self.columns = index + 1
        for widgets in self._camera_widgets.values():
            widgets[4].setMinimumHeight(self._canvas_minimum_height())
        self.set_cameras(self._cameras)

    def _canvas_minimum_height(self):
        return {1: 380, 2: 280, 3: 240, 4: 220}[self.columns]

    def _set_paused(self, paused):
        self.paused = paused
        self.pause_button.setText('Resume' if paused else 'Pause')

    def set_frame(self, camera_id, image_data, detections=None):
        if self.paused:
            return
        widgets = self._camera_widgets.get(camera_id)
        if widgets:
            widgets[4].set_frame(image_data)
            detection_list = detections or []
            count_text = (
                f"{len(detection_list)} objects"
                + (
                    ' · ' + ', '.join(
                        str(item.get('object_name', 'object'))
                        for item in detection_list
                    )
                    if detection_list
                    else ''
                )
            )
            if widgets[5].text() != count_text:
                widgets[5].setText(count_text)

    def set_stream_status(self, connected, message=''):
        self.status.setText(
            'Live stream connected'
            if connected
            else message or 'Live stream disconnected',
        )

    def showEvent(self, event):
        super().showEvent(event)
        self._schedule_visible_snapshot_load()

    def set_events(self, events):
        incoming_events = [
            event for event in events
            if event.get('id') is not None
        ]
        if not incoming_events and not self._event_items_by_id:
            if self._empty_events_item is None:
                self._empty_events_item = QListWidgetItem('No events recorded')
                self._empty_events_item.setFlags(Qt.ItemFlag.NoItemFlags)
                self.events.addItem(self._empty_events_item)
            self.events_summary.setText('0 events')
            return

        known_ids = set(self._event_items_by_id)
        oldest_known_id = min(known_ids) if known_ids else None
        new_events = [
            event for event in incoming_events
            if event['id'] not in known_ids
        ]

        if oldest_known_id is not None and any(
            event['id'] < oldest_known_id for event in new_events
        ):
            self.events.clear()
            self._event_items_by_id.clear()
            self._empty_events_item = None
            new_events = sorted(
                incoming_events,
                key=lambda event: event['id'],
                reverse=True,
            )
            insert_at_front = False
        else:
            insert_at_front = bool(known_ids)

        if new_events and self._empty_events_item is not None:
            self.events.takeItem(self.events.row(self._empty_events_item))
            self._empty_events_item = None

        if insert_at_front:
            new_events.reverse()
            for event in new_events:
                self._add_event_item(event, insert_at_front=True)
        else:
            for event in new_events:
                self._add_event_item(event)

        for event in incoming_events:
            item = self._event_items_by_id.get(event['id'])
            if (
                item is not None
                and item.data(Qt.ItemDataRole.UserRole) != event
            ):
                item.setData(Qt.ItemDataRole.UserRole, event)

        self.events_summary.setText(
            f'All {len(self._event_items_by_id):,} events'
        )
        self._schedule_visible_snapshot_load()

    def _add_event_item(self, event, insert_at_front=False):
        object_name = str(event.get('object_name') or 'Unknown object')
        event_type = str(event.get('event_type') or 'Event').upper()
        camera_name = str(event.get('camera_name') or 'Unknown camera')
        timestamp = str(event.get('timestamp') or '')
        event_id = event['id']
        text = (
            f'{self._event_time_label(timestamp)}  |  {object_name.title()} '
            f'{event_type}  |  {camera_name}  |  #{event_id}'
        )
        tooltip = (
            f'{object_name.title()} {event_type}\n'
            f'Camera: {camera_name}\nTime: {timestamp or "Unknown"}'
        )
        item = QListWidgetItem(QIcon(self._no_snapshot_pixmap), text)
        item.setSizeHint(QSize(600, 36))
        item.setToolTip(tooltip)
        item.setData(Qt.ItemDataRole.UserRole, event)
        if insert_at_front:
            self.events.insertItem(0, item)
        else:
            self.events.addItem(item)
        self._event_items_by_id[event_id] = item

    def _schedule_visible_snapshot_load(self, _value=None):
        if self._snapshot_update_scheduled:
            return
        self._snapshot_update_scheduled = True
        QTimer.singleShot(0, self._load_visible_snapshots)

    def _load_visible_snapshots(self):
        self._snapshot_update_scheduled = False
        if not self.events.count() or not self.events.isVisible():
            return

        first = self.events.indexAt(QPoint(10, 5))
        last = self.events.indexAt(
            QPoint(10, max(5, self.events.viewport().height() - 2))
        )
        if not first.isValid():
            return
        start = first.row()
        end = last.row() if last.isValid() else start + 5
        end = min(self.events.count() - 1, end + 2)
        for row in range(start, end + 1):
            item = self.events.item(row)
            if item.data(self._snapshot_loaded_role):
                continue
            event = item.data(Qt.ItemDataRole.UserRole)
            item.setData(self._snapshot_loaded_role, True)
            self._request_snapshot(event)

    @staticmethod
    def _event_time_label(timestamp):
        try:
            return datetime.fromisoformat(
                timestamp.replace('Z', '+00:00')
            ).astimezone().strftime('%H:%M:%S')
        except ValueError:
            return timestamp

    @staticmethod
    def _make_snapshot_placeholder(label):
        pixmap = QPixmap(72, 50)
        pixmap.fill(QColor('#172338'))
        painter = QPainter(pixmap)
        painter.setPen(QColor('#94a3b8'))
        painter.drawText(
            pixmap.rect(),
            Qt.AlignmentFlag.AlignCenter,
            label,
        )
        painter.end()
        return pixmap

    def _request_snapshot(self, event):
        event_id = event.get('id')
        snapshot_path = event.get('snapshot_path')
        if not self.api or event_id is None or not snapshot_path:
            self._store_snapshot(
                (self.api.base_url, event_id) if self.api else ('', event_id),
                event_id,
                None,
                'No snapshot was saved',
            )
            return

        cache_key = (self.api.base_url, event_id)
        if cache_key in self._snapshot_cache:
            self._apply_snapshot_to_items(
                event_id,
                self._snapshot_cache[cache_key],
            )
            return

        def loaded(image_data):
            self._store_snapshot(cache_key, event_id, image_data)

        if self.api_tasks is not None:
            self.api_tasks.submit(
                lambda: self.api.snapshot(event_id),
                loaded,
                lambda error: self._store_snapshot(
                    cache_key,
                    event_id,
                    None,
                    f'Could not load snapshot: {error}',
                ),
            )
        else:
            try:
                image_data = self.api.snapshot(event_id)
                self._store_snapshot(cache_key, event_id, image_data)
            except Exception as error:
                self._store_snapshot(
                    cache_key,
                    event_id,
                    None,
                    f'Could not load snapshot: {error}',
                )

    def _store_snapshot(self, cache_key, event_id, image_data, error=None):
        if error:
            logger.warning(
                'Unable to load snapshot for event %s: %s',
                event_id,
                error,
            )
            cached = (self._snapshot_error_pixmap, error)
        elif not image_data:
            cached = (
                self._no_snapshot_pixmap,
                'No snapshot was saved',
            )
        else:
            pixmap = QPixmap()
            if not pixmap.loadFromData(image_data):
                cached = (
                    self._snapshot_error_pixmap,
                    'Snapshot image could not be decoded',
                )
            else:
                cached = (
                    pixmap.scaled(
                        QSize(72, 50),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    ),
                    None,
                )
        self._snapshot_cache[cache_key] = cached
        if len(self._snapshot_cache) > 100:
            oldest_key = next(iter(self._snapshot_cache))
            del self._snapshot_cache[oldest_key]
        self._apply_snapshot_to_items(event_id, cached)

    def _apply_snapshot_to_items(self, event_id, cached):
        pixmap, snapshot_error = cached
        for row in range(self.events.count()):
            item = self.events.item(row)
            event = item.data(Qt.ItemDataRole.UserRole)
            if event.get('id') != event_id:
                continue
            item.setIcon(QIcon(pixmap))
            if snapshot_error:
                item.setToolTip(f'{item.toolTip()}\n{snapshot_error}')


class ZoneSettingsDialog(QDialog):
    def __init__(self, zone=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Zone objects and alerts')
        self.resize(620, 560)
        self.zone = zone or {}
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(self.zone.get('name', ''))
        form.addRow('Zone name', self.name)
        self.enabled = QCheckBox('Zone enabled')
        self.enabled.setChecked(self.zone.get('enabled', True))
        form.addRow('', self.enabled)
        self.telegram = QCheckBox('Send zone photos and clips to Telegram')
        self.telegram.setChecked(self.zone.get('telegram_enabled', False))
        form.addRow('', self.telegram)
        layout.addLayout(form)
        self.all_classes = QCheckBox('Catch all object classes')
        selected = set(self.zone.get('selected_categories') or [])
        self.all_classes.setChecked(not selected)
        layout.addWidget(self.all_classes)
        layout.addWidget(QLabel('Choose detected object classes:'))
        self.classes = QListWidget()
        categories = list(COCO_CLASSES)
        categories.extend(sorted(selected.difference(COCO_CLASSES)))
        for category in categories:
            item = QListWidgetItem(category)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked
                if not selected or category in selected
                else Qt.CheckState.Unchecked,
            )
            self.classes.addItem(item)
        layout.addWidget(self.classes, 1)
        custom_row = QHBoxLayout()
        self.custom_name = QLineEdit()
        self.custom_name.setPlaceholderText('Add a custom object class')
        custom_row.addWidget(self.custom_name)
        custom_row.addWidget(make_button('Add', self._add_custom))
        layout.addLayout(custom_row)
        self.all_classes.toggled.connect(self._set_class_controls)
        self._set_class_controls(self.all_classes.isChecked())
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _set_class_controls(self, all_selected):
        self.classes.setEnabled(not all_selected)
        self.custom_name.setEnabled(not all_selected)

    def _add_custom(self):
        category = ' '.join(self.custom_name.text().strip().split())
        if not category:
            QMessageBox.warning(self, 'Object class required', 'Enter a class name first.')
            return
        existing = {
            self.classes.item(index).text().casefold()
            for index in range(self.classes.count())
        }
        if category.casefold() in existing:
            QMessageBox.information(self, 'Already added', 'That class is already in the list.')
            return
        item = QListWidgetItem(category)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked)
        self.classes.addItem(item)
        self.all_classes.setChecked(False)
        self.custom_name.clear()

    def values(self):
        selected = [
            self.classes.item(index).text()
            for index in range(self.classes.count())
            if self.classes.item(index).checkState() == Qt.CheckState.Checked
        ]
        if self.all_classes.isChecked():
            selected = []
        return {
            'name': self.name.text().strip(),
            'enabled': self.enabled.isChecked(),
            'telegram_enabled': self.telegram.isChecked(),
            'selected_categories': selected,
            'alert_enabled': True,
        }

    def accept(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, 'Zone name required', 'Enter a zone name.')
            return
        if not self.all_classes.isChecked() and not any(
            self.classes.item(index).checkState() == Qt.CheckState.Checked
            for index in range(self.classes.count())
        ):
            QMessageBox.warning(
                self,
                'Select object classes',
                'Select at least one class or enable Catch all object classes.',
            )
            return
        super().accept()


class ZonesPage(QWidget):
    camera_action = Signal(dict)

    def __init__(self, api, refresh, parent=None, api_tasks=None):
        super().__init__(parent)
        self.api = api
        self.api_tasks = api_tasks
        self.refresh = refresh
        self.cameras = []
        self.zones = []
        self.frames = {}
        self._has_data = False
        self._color_index = 0
        layout = QVBoxLayout(self)
        title = QLabel('Detection Zones')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        layout.addWidget(title)
        controls = QHBoxLayout()
        self.camera = QComboBox()
        self.camera.currentIndexChanged.connect(self._select_camera)
        controls.addWidget(self.camera)
        self.camera_button = make_button('Start camera', self._toggle_camera)
        controls.addWidget(self.camera_button)
        self.rectangle_button = make_button(
            'Draw rectangle',
            lambda: self._start_drawing('rectangle'),
            'Drag from one corner to the opposite corner.',
        )
        self.polygon_button = make_button(
            'Draw polygon',
            lambda: self._start_drawing('polygon'),
            'Click each corner once. Do not cross the outline.',
        )
        self.clear_button = make_button('Clear drawing', self.canvas_clear)
        self.finish_button = make_button('Finish zone', self._finish_drawing)
        self.cancel_button = make_button('Cancel', self._cancel_drawing)
        controls.addWidget(self.rectangle_button)
        controls.addWidget(self.polygon_button)
        controls.addWidget(self.clear_button)
        controls.addWidget(self.finish_button)
        controls.addWidget(self.cancel_button)
        controls.addStretch(1)
        layout.addLayout(controls)
        body = QHBoxLayout()
        self.canvas = VideoCanvas()
        self.canvas.zone_drawn.connect(self._finish_drawing)
        self.canvas.setMinimumWidth(280)
        self.zone_list = QListWidget()
        self.zone_list.setMinimumWidth(180)
        self.content_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.content_splitter.setHandleWidth(8)
        self.content_splitter.setChildrenCollapsible(False)
        self.content_splitter.setStyleSheet(
            'QSplitter::handle {background:#263449;}'
            'QSplitter::handle:hover {background:#60a5fa;}'
        )
        self.content_splitter.setToolTip(
            'Drag the divider to resize the camera preview and zone list.'
        )
        self.content_splitter.addWidget(self.canvas)
        self.content_splitter.addWidget(self.zone_list)
        self.content_splitter.setSizes([600, 400])
        self.zone_splitter_settings = QSettings(
            'LiveMonitoring',
            'LiveMonitoring',
        )
        saved_sizes = self.zone_splitter_settings.value(
            'zone_preview_splitter_sizes',
            [],
        )
        if (
            isinstance(saved_sizes, list)
            and len(saved_sizes) == 2
            and all(isinstance(size, int) and size > 0 for size in saved_sizes)
        ):
            self.content_splitter.setSizes(saved_sizes)
        elif saved_sizes:
            logger.warning(
                'Ignoring invalid saved Detection Zones splitter sizes: %r',
                saved_sizes,
            )
        self.content_splitter.splitterMoved.connect(
            self._save_splitter_sizes,
        )
        body.addWidget(self.content_splitter)
        layout.addLayout(body, 1)
        self._set_drawing_controls(False)

    def _save_splitter_sizes(self, *_):
        self.zone_splitter_settings.setValue(
            'zone_preview_splitter_sizes',
            self.content_splitter.sizes(),
        )

    def set_data(self, cameras, zones):
        selected = self.camera.currentData()
        cameras = list(cameras)
        zones = list(zones)
        if self._has_data and cameras == self.cameras and zones == self.zones:
            return
        self._has_data = True
        self.cameras = cameras
        self.zones = zones
        self.camera.blockSignals(True)
        self.camera.clear()
        for camera in cameras:
            self.camera.addItem(camera.get('name', 'Camera'), camera.get('id'))
        index = self.camera.findData(selected)
        if index < 0 and cameras:
            connected = next(
                (i for i, camera in enumerate(cameras) if camera.get('status') == 'connected'),
                0,
            )
            index = connected
        self.camera.setCurrentIndex(index)
        self.camera.blockSignals(False)
        self._populate_zones()
        self._select_camera()

    def set_frame(self, camera_id, image_data):
        self.frames[camera_id] = image_data
        if self.camera.currentData() == camera_id:
            self.canvas.set_frame(image_data)

    def _selected_camera(self):
        camera_id = self.camera.currentData()
        return next((item for item in self.cameras if item.get('id') == camera_id), None)

    def _select_camera(self, *_):
        camera = self._selected_camera()
        if camera is None:
            self.canvas.set_frame(b'')
            self.canvas.set_zones([])
            self.camera_button.setEnabled(False)
            return
        self.camera_button.setEnabled(True)
        self.camera_button.setText(
            'Stop camera' if camera.get('status') == 'connected' else 'Start camera',
        )
        self.canvas.set_zones([
            zone for zone in self.zones if zone.get('camera_id') == camera['id']
        ])
        self.canvas.set_frame(b'')
        frame = self.frames.get(camera['id'])
        if frame:
            self.canvas.set_frame(frame)

    def _toggle_camera(self):
        camera = self._selected_camera()
        if camera:
            self.camera_action.emit(camera)

    def _start_drawing(self, mode):
        camera = self._selected_camera()
        if camera is None or camera.get('status') != 'connected':
            QMessageBox.warning(self, 'Camera required', 'Start the selected camera before drawing a zone.')
            return
        if camera.get('id') not in self.frames:
            QMessageBox.warning(self, 'Waiting for video', 'Wait for a live frame before drawing.')
            return
        self.canvas.set_drawing_mode(mode)
        self._set_drawing_controls(True)

    def _set_drawing_controls(self, drawing):
        self.rectangle_button.setVisible(not drawing)
        self.polygon_button.setVisible(not drawing)
        self.clear_button.setVisible(drawing)
        self.finish_button.setVisible(drawing)
        self.cancel_button.setVisible(drawing)

    def canvas_clear(self):
        self.canvas.clear_draft()

    def _cancel_drawing(self):
        self.canvas.set_drawing_mode(None)
        self._set_drawing_controls(False)

    def _finish_drawing(self):
        camera = self._selected_camera()
        coords = self.canvas.draft_coordinates()
        if camera is None or not coords:
            return
        mode = self.canvas.drawing_mode
        if mode == 'rectangle' and len(coords) == 4:
            if coords[2] - coords[0] < 0.01 or coords[3] - coords[1] < 0.01:
                QMessageBox.warning(self, 'Zone too small', 'Drag a larger rectangle.')
                return
        if mode == 'polygon' and len(coords) < 6:
            QMessageBox.warning(self, 'More points needed', 'Add at least three polygon points.')
            return
        if mode == 'polygon' and not _is_simple_polygon(coords):
            QMessageBox.warning(
                self,
                'Invalid polygon',
                'The outline has repeated points or crosses itself. Clear it and click each corner once.',
            )
            return
        dialog = ZoneSettingsDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        selected = dialog.values()
        colors = {zone.get('color', '').upper() for zone in self.zones}
        color = next(
            (item for item in ZONE_COLORS if item.upper() not in colors),
            ZONE_COLORS[self._color_index % len(ZONE_COLORS)],
        )
        self._color_index += 1
        payload = {
            'camera_id': camera['id'],
            'zone_type': mode,
            'coordinates': coords,
            'color': color,
            **selected,
        }
        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.post('/api/zones', payload),
            lambda _result: self._zone_saved(),
            'Could not save zone',
        )

    def _zone_saved(self):
        self._cancel_drawing()
        self.refresh()

    def _populate_zones(self):
        self.zone_list.clear()
        camera_id = self.camera.currentData()
        for zone in self.zones:
            if zone.get('camera_id') != camera_id:
                continue
            label = f"{zone.get('name')}  |  {'ON' if zone.get('enabled') else 'OFF'}"
            invalid_polygon = (
                zone.get('zone_type') == 'polygon'
                and not _is_simple_polygon(zone.get('coordinates'))
            )
            if invalid_polygon:
                label += '  |  Invalid outline'
            if zone.get('telegram_enabled'):
                label += '  |  Telegram'
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, zone)
            self.zone_list.addItem(item)
            controls = QWidget()
            row = QHBoxLayout(controls)
            row.setContentsMargins(2, 0, 2, 0)
            row.setSpacing(8)
            zone_label = QLabel(label)
            zone_label.setToolTip(
                f'{label}. Delete and redraw this zone if its outline crosses itself.'
                if invalid_polygon else label
            )
            row.addWidget(zone_label, 1)
            row.addWidget(make_button(
                'Edit',
                lambda checked=False, item=zone: self._edit_zone(item),
                'Edit zone settings',
            ))
            row.addWidget(make_button(
                'Delete',
                lambda checked=False, item=zone: self._delete_zone(item),
                'Delete this zone',
            ))
            controls.setMinimumHeight(48)
            item.setSizeHint(controls.sizeHint().expandedTo(QSize(0, 48)))
            self.zone_list.setItemWidget(item, controls)

    def _edit_zone(self, zone):
        dialog = ZoneSettingsDialog(zone, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.put(f"/api/zones/{zone['id']}", values),
            lambda _result: self.refresh(),
            'Could not update zone',
        )

    def _delete_zone(self, zone):
        answer = QMessageBox.question(
            self,
            'Delete zone',
            f"Delete zone '{zone['name']}'?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        run_api_operation(
            self.api_tasks,
            self,
            lambda: self.api.delete(f"/api/zones/{zone['id']}"),
            lambda _result: self.refresh(),
            'Could not delete zone',
        )

