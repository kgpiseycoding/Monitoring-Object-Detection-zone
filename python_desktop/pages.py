from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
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
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .widgets import EventDetailsDialog, VideoCanvas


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

ZONE_COLORS = [
    '#4ADE80', '#60A5FA', '#F472B6', '#FBBF24',
    '#A78BFA', '#FB7185', '#2DD4BF', '#F97316',
]


def show_error(parent, title, error):
    QMessageBox.critical(parent, title, str(error))


def make_button(label, callback, tooltip=None):
    button = QPushButton(label)
    if tooltip:
        button.setToolTip(tooltip)
    button.clicked.connect(callback)
    return button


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
            ('Today Events', 'todays_events'),
        ]
        for index, (title, key) in enumerate(labels):
            card = QFrame()
            card.setStyleSheet(
                'QFrame {background:#111b2e;border:1px solid #263449;'
                'border-radius:8px;padding:8px;}'
            )
            card_layout = QVBoxLayout(card)
            card_layout.addWidget(QLabel(title))
            value = QLabel(str(stats.get(key, 0)))
            value.setStyleSheet('font-size:22px;font-weight:700;color:#4ade80;')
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
        form = QFormLayout(self)
        self.name = QLineEdit((camera or {}).get('name', ''))
        self.source = QLineEdit((camera or {}).get('source_url', ''))
        self.kind = QComboBox()
        self.kind.addItems(['rtsp', 'usb', 'file'])
        self.kind.setCurrentText((camera or {}).get('camera_type', 'rtsp'))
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
    def __init__(self, api, refresh, parent=None):
        super().__init__(parent)
        self.api = api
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
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.table, 1)

    def set_cameras(self, cameras):
        self.cameras = list(cameras)
        self.table.setRowCount(len(cameras))
        for row, camera in enumerate(cameras):
            for column, key in enumerate(('name', 'camera_type', 'source_url', 'status')):
                self.table.setItem(row, column, QTableWidgetItem(str(camera.get(key, ''))))
            actions = QWidget()
            buttons = QHBoxLayout(actions)
            buttons.setContentsMargins(2, 0, 2, 0)
            connected = camera.get('status') == 'connected'
            buttons.addWidget(make_button(
                'Disconnect' if connected else 'Connect',
                lambda checked=False, item=camera: self.toggle(item),
            ))
            buttons.addWidget(make_button(
                'Edit',
                lambda checked=False, item=camera: self.edit_camera(item),
            ))
            buttons.addWidget(make_button(
                'Delete',
                lambda checked=False, item=camera: self.delete_camera(item),
            ))
            self.table.setCellWidget(row, 4, actions)

    def add_camera(self):
        dialog = CameraDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api.post('/api/cameras', dialog.values())
            self.refresh()
        except Exception as error:
            show_error(self, 'Could not add camera', error)

    def edit_camera(self, camera):
        dialog = CameraDialog(camera, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api.put(f"/api/cameras/{camera['id']}", dialog.values())
            self.refresh()
        except Exception as error:
            show_error(self, 'Could not update camera', error)

    def delete_camera(self, camera):
        answer = QMessageBox.question(
            self,
            'Delete camera',
            f"Delete camera '{camera['name']}' and its zones?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.api.delete(f"/api/cameras/{camera['id']}")
            self.refresh()
        except Exception as error:
            show_error(self, 'Could not delete camera', error)

    def toggle(self, camera):
        action = 'disconnect' if camera.get('status') == 'connected' else 'connect'
        try:
            self.api.post(f"/api/cameras/{camera['id']}/{action}")
            self.refresh()
        except Exception as error:
            show_error(self, 'Camera operation failed', error)


class EventsPage(QWidget):
    def __init__(self, api, open_event, refresh, parent=None):
        super().__init__(parent)
        self.api = api
        self.open_event = open_event
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel('Detection Events')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(make_button('Refresh', refresh, 'Refresh events'))
        layout.addLayout(header)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ['ID', 'Object', 'Event', 'Camera', 'Zone', 'Time', 'Confidence'],
        )
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(self._open_row)
        layout.addWidget(self.table, 1)
        self.events = []

    def set_events(self, events):
        self.events = list(events)
        self.table.setRowCount(len(events))
        for row, event in enumerate(events):
            values = (
                event.get('id'),
                event.get('object_name'),
                event.get('event_type'),
                event.get('camera_name'),
                event.get('zone_name'),
                event.get('timestamp'),
                f"{float(event.get('confidence') or 0) * 100:.0f}%",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value)))

    def _open_row(self, row, _column):
        if 0 <= row < len(self.events):
            self.open_event(self.events[row])


class StatisticsPage(QWidget):
    def __init__(self, refresh, parent=None):
        super().__init__(parent)
        self.refresh = refresh
        self.layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel('Object Statistics')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(make_button('Refresh', refresh, 'Refresh statistics'))
        self.layout.addLayout(header)
        self.content = QGridLayout()
        self.layout.addLayout(self.content)
        self.layout.addStretch(1)

    def set_data(self, stats, events):
        while self.content.count():
            item = self.content.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for index, (title, key) in enumerate([
            ('Detected objects', 'total_detected_objects'),
            ('People', 'people_detected'),
            ('Vehicles', 'vehicles_detected'),
            ('Alerts', 'total_alerts'),
        ]):
            card = QLabel(f"{title}\n{stats.get(key, 0)}")
            card.setStyleSheet(
                'background:#111b2e;border:1px solid #263449;'
                'border-radius:8px;padding:20px;font-size:18px;'
            )
            self.content.addWidget(card, 0, index)
        enters = sum(
            1 for event in events
            if str(event.get('event_type', '')).upper() == 'ENTER'
        )
        exits = sum(
            1 for event in events
            if str(event.get('event_type', '')).upper() == 'EXIT'
        )
        event_types = QLabel(f'Event types    Entries: {enters}    Exits: {exits}')
        event_types.setStyleSheet(
            'background:#111b2e;border:1px solid #263449;'
            'border-radius:8px;padding:14px;',
        )
        self.content.addWidget(event_types, 1, 0, 1, 4)
        object_counts = {}
        camera_counts = {}
        for event in events:
            name = event.get('object_name', 'unknown')
            camera = event.get('camera_name', 'unknown')
            object_counts[name] = object_counts.get(name, 0) + 1
            camera_counts[camera] = camera_counts.get(camera, 0) + 1
        self.content.addWidget(self._breakdown('Events by object', object_counts), 2, 0, 1, 2)
        self.content.addWidget(self._breakdown('Events by camera', camera_counts), 2, 2, 1, 2)

    @staticmethod
    def _breakdown(title, counts):
        box = QFrame()
        box.setStyleSheet('background:#111b2e;border-radius:8px;padding:12px;')
        layout = QVBoxLayout(box)
        layout.addWidget(QLabel(title))
        if not counts:
            layout.addWidget(QLabel('No events recorded.'))
        for name, count in sorted(counts.items(), key=lambda item: -item[1]):
            layout.addWidget(QLabel(f'{name}: {count}'))
        return box


class PlaceholderPage(QWidget):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        label = QLabel(title)
        label.setStyleSheet('font-size:24px;font-weight:700;')
        layout.addWidget(label)
        layout.addWidget(QLabel('This section is not implemented in the current system.'))
        layout.addStretch(1)


class SettingsPage(QWidget):
    def __init__(self, api, save_base_url, parent=None):
        super().__init__(parent)
        self.api = api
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
        try:
            self.save_base_url(self.base_url.text().strip())
            QMessageBox.information(self, 'Settings saved', 'Backend API URL saved.')
        except Exception as error:
            show_error(self, 'Could not save API URL', error)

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
        try:
            self._update(changes)
            self.bot_token.clear()
            QMessageBox.information(self, 'Settings saved', 'Telegram settings saved.')
        except Exception as error:
            show_error(self, 'Could not save Telegram settings', error)

    def _clear_telegram(self):
        if QMessageBox.question(
            self,
            'Remove Telegram credentials',
            'Remove the configured Telegram bot token and chat ID?',
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            self._update({'telegram_clear': True})
            self.chat_id.clear()
            self.bot_token.clear()
        except Exception as error:
            show_error(self, 'Could not remove Telegram credentials', error)

    def _save_threshold(self, value):
        self._update_with_feedback({'confidence_threshold': value})

    def _update_with_feedback(self, changes):
        try:
            self._update(changes)
        except Exception as error:
            show_error(self, 'Could not save setting', error)

    def _update(self, changes):
        settings = self.api.put('/api/settings', changes)
        self.set_data(settings)


class LivePage(QWidget):
    camera_action = Signal(dict)
    test_sound = Signal()

    def __init__(self, open_event, refresh, parent=None):
        super().__init__(parent)
        self.open_event = open_event
        self.refresh = refresh
        self.paused = False
        self.columns = 2
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel('Live Monitoring')
        title.setStyleSheet('font-size:24px;font-weight:700;')
        header.addWidget(title)
        header.addStretch(1)
        self.status = QLabel('Connecting to streams…')
        header.addWidget(self.status)
        self.views = QComboBox()
        self.views.addItems(['1 view', '4 views', '9 views', '16 views'])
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
        content = QHBoxLayout()
        self.video_area = QScrollArea()
        self.video_area.setWidgetResizable(True)
        self.video_widget = QWidget()
        self.video_grid = QGridLayout(self.video_widget)
        self.video_area.setWidget(self.video_widget)
        content.addWidget(self.video_area, 3)
        side = QVBoxLayout()
        side.addWidget(QLabel('Detection Events'))
        self.events = QListWidget()
        self.events.itemDoubleClicked.connect(
            lambda item: self.open_event(item.data(Qt.ItemDataRole.UserRole)),
        )
        side.addWidget(self.events, 1)
        content.addLayout(side, 1)
        layout.addLayout(content, 1)
        self._camera_widgets = {}
        self._cameras = []

    def set_cameras(self, cameras):
        self._cameras = list(cameras)
        ids = {camera['id'] for camera in cameras}
        for camera_id in set(self._camera_widgets) - ids:
            wrapper = self._camera_widgets.pop(camera_id)
            wrapper.deleteLater()
        for index, camera in enumerate(cameras):
            camera_id = camera['id']
            if camera_id not in self._camera_widgets:
                wrapper = QWidget()
                card_layout = QVBoxLayout(wrapper)
                header = QHBoxLayout()
                name = QLabel(camera['name'])
                header.addWidget(name)
                state = QLabel(camera.get('status', 'offline').upper())
                header.addWidget(state)
                header.addStretch(1)
                button = make_button(
                    'Stop' if camera.get('status') == 'connected' else 'Start',
                    lambda checked=False, item=camera: self.camera_action.emit(item),
                )
                header.addWidget(button)
                canvas = VideoCanvas()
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
        self.set_cameras(self._cameras)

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
            widgets[5].setText(
                f"{len(detection_list)} objects"
                + (
                    ' · ' + ', '.join(
                        str(item.get('object_name', 'object'))
                        for item in detection_list
                    )
                    if detection_list
                    else ''
                ),
            )

    def set_stream_status(self, connected, message=''):
        self.status.setText(
            'Live stream connected'
            if connected
            else message or 'Live stream disconnected',
        )

    def set_events(self, events):
        self.events.clear()
        for event in events[:50]:
            item = QListWidgetItem(
                f"{event.get('object_name')} {event.get('event_type')} · "
                f"{event.get('camera_name')} · #{event.get('id')}"
            )
            item.setData(Qt.ItemDataRole.UserRole, event)
            self.events.addItem(item)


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
        self.telegram = QCheckBox('Send detection photos to Telegram')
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

    def __init__(self, api, refresh, parent=None):
        super().__init__(parent)
        self.api = api
        self.refresh = refresh
        self.cameras = []
        self.zones = []
        self.frames = {}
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
        )
        self.polygon_button = make_button(
            'Draw polygon',
            lambda: self._start_drawing('polygon'),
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
        body.addWidget(self.canvas, 3)
        self.zone_list = QListWidget()
        body.addWidget(self.zone_list, 2)
        layout.addLayout(body, 1)
        self._set_drawing_controls(False)

    def set_data(self, cameras, zones):
        selected = self.camera.currentData()
        self.cameras = list(cameras)
        self.zones = list(zones)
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
        try:
            self.api.post('/api/zones', payload)
            self._cancel_drawing()
            self.refresh()
        except Exception as error:
            show_error(self, 'Could not save zone', error)

    def _populate_zones(self):
        self.zone_list.clear()
        camera_id = self.camera.currentData()
        for zone in self.zones:
            if zone.get('camera_id') != camera_id:
                continue
            label = f"{zone.get('name')}  |  {'ON' if zone.get('enabled') else 'OFF'}"
            if zone.get('telegram_enabled'):
                label += '  |  Telegram'
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, zone)
            self.zone_list.addItem(item)
            controls = QWidget()
            row = QHBoxLayout(controls)
            row.setContentsMargins(2, 0, 2, 0)
            row.addWidget(QLabel(label), 1)
            row.addWidget(make_button(
                'Edit',
                lambda checked=False, item=zone: self._edit_zone(item),
            ))
            row.addWidget(make_button(
                'Delete',
                lambda checked=False, item=zone: self._delete_zone(item),
            ))
            self.zone_list.setItemWidget(item, controls)

    def _edit_zone(self, zone):
        dialog = ZoneSettingsDialog(zone, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.api.put(f"/api/zones/{zone['id']}", dialog.values())
            self.refresh()
        except Exception as error:
            show_error(self, 'Could not update zone', error)

    def _delete_zone(self, zone):
        answer = QMessageBox.question(
            self,
            'Delete zone',
            f"Delete zone '{zone['name']}'?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.api.delete(f"/api/zones/{zone['id']}")
            self.refresh()
        except Exception as error:
            show_error(self, 'Could not delete zone', error)

