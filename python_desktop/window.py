from PySide6.QtCore import QSettings, QThread, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .api_client import ApiClient, ApiTaskManager
from .pages import (
    CamerasPage,
    DashboardPage,
    EventsPage,
    LivePage,
    SettingsPage,
    StatisticsPage,
    ZonesPage,
)
from .streams import JsonWebSocketThread
from .widgets import APP_STYLESHEET, DetectionSound, EventDetailsDialog


NAV_ITEMS = [
    'Dashboard',
    'Live Monitoring',
    'Camera Management',
    'Detection Zones',
    'Detection Events',
    'Object Statistics',
    'Settings',
]


class _DashboardRefreshThread(QThread):
    result_ready = Signal(object, object)

    def __init__(self, api, parent=None):
        super().__init__(parent)
        self.api = api

    def run(self):
        try:
            self.result_ready.emit(self.api.load_dashboard(), None)
        except Exception as error:
            self.result_ready.emit(None, str(error))


class MainWindow(QMainWindow):
    def __init__(self, base_url, parent=None):
        super().__init__(parent)
        self.api = ApiClient(base_url)
        self.api_tasks = ApiTaskManager(self)
        self.settings = QSettings('LiveMonitoring', 'LiveMonitoring')
        self.cameras = []
        self.zones = []
        self.events = []
        self.stats = {}
        self.app_settings = {}
        self._dashboard_refresh_thread = None
        self._dashboard_refresh_silent = True
        self._refresh_requested = False
        self._pending_refresh_silent = True
        self.setWindowTitle('Live Monitoring')
        self.resize(1440, 900)
        self.setMinimumSize(980, 640)
        self.setStyleSheet(APP_STYLESHEET)
        self.detection_sound = DetectionSound()
        self._build_ui()
        self._open_streams()
        self.refresh_data()
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(
            lambda: self.refresh_data(silent=True, queue_if_busy=False)
        )
        self.refresh_timer.start(10000)

    def _build_ui(self):
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(230)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 12)
        sidebar_layout.setSpacing(8)
        brand = QLabel('LIVE\nMONITORING')
        brand.setAlignment(Qt.AlignmentFlag.AlignLeft)
        brand.setStyleSheet(
            'font-size:17px;font-weight:800;color:#60a5fa;'
            'padding:18px 20px 14px 20px;',
        )
        sidebar_layout.addWidget(brand)
        self.navigation = QListWidget()
        self.navigation.setObjectName('navigation')
        for label in NAV_ITEMS:
            self.navigation.addItem(QListWidgetItem(label))
        self.navigation.setCurrentRow(0)
        self.navigation.currentRowChanged.connect(self._select_page)
        sidebar_layout.addWidget(self.navigation, 1)
        self.connection_status = QLabel('Starting…')
        self.connection_status.setWordWrap(True)
        self.connection_status.setStyleSheet('color:#94a3b8;padding:10px;')
        sidebar_layout.addWidget(self.connection_status)
        layout.addWidget(sidebar)

        self.pages = QStackedWidget()
        self.dashboard_page = DashboardPage(self.refresh_data, self.open_event)
        self.live_page = LivePage(
            self.open_event,
            self.refresh_data,
            api=self.api,
            api_tasks=self.api_tasks,
        )
        self.camera_page = CamerasPage(
            self.api,
            self.refresh_data,
            api_tasks=self.api_tasks,
        )
        self.zone_page = ZonesPage(
            self.api,
            self.refresh_data,
            api_tasks=self.api_tasks,
        )
        self.events_page = EventsPage(
            self.api,
            self.open_event,
            self.refresh_data,
            play_event=lambda event: self.open_event(event, autoplay=True),
        )
        self.statistics_page = StatisticsPage(self.refresh_data)
        self.settings_page = SettingsPage(
            self.api,
            self._save_base_url,
            api_tasks=self.api_tasks,
        )
        self.pages_list = [
            self.dashboard_page,
            self.live_page,
            self.camera_page,
            self.zone_page,
            self.events_page,
            self.statistics_page,
            self.settings_page,
        ]
        for page in self.pages_list:
            self.pages.addWidget(page)
            page_layout = page.layout()
            if page_layout is not None:
                page_layout.setContentsMargins(24, 20, 24, 20)
                page_layout.setSpacing(16)
        self.live_page.camera_action.connect(self._toggle_camera)
        self.live_page.test_sound.connect(self.detection_sound.play)
        self.zone_page.camera_action.connect(self._toggle_camera)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self.statusBar().showMessage('Ready')

    def _select_page(self, index):
        if 0 <= index < self.pages.count():
            self.pages.setCurrentIndex(index)
            self.monitoring_stream.set_preview_enabled(index in {1, 3})
            if index == 0:
                self.dashboard_page.set_data(self.stats, self.events)
            elif index == 1:
                self.live_page.set_events(self.events)
            elif index == 4:
                self.events_page.set_events(self.events)
            elif index == 5:
                self.statistics_page.set_data(self.stats, self.events)
            elif index == 6:
                self.settings_page.set_data(self.app_settings)

    def _open_streams(self):
        self._stop_streams()
        self.monitoring_stream = JsonWebSocketThread(
            self.api.base_url,
            '/ws/monitoring',
            self,
        )
        self.monitoring_stream.set_preview_enabled(
            self.pages.currentIndex() in {1, 3},
        )
        self.monitoring_stream.message_received.connect(self._on_monitoring_message)
        self.monitoring_stream.connection_changed.connect(self._on_monitoring_connection)
        self.monitoring_stream.start()
        self.events_stream = JsonWebSocketThread(
            self.api.base_url,
            '/ws/events',
            self,
        )
        self.events_stream.message_received.connect(self._on_event_message)
        self.events_stream.connection_changed.connect(self._on_events_connection)
        self.events_stream.start()

    def _stop_streams(self):
        for name in ('monitoring_stream', 'events_stream'):
            stream = getattr(self, name, None)
            if stream is not None and stream.isRunning():
                stream.stop()

    def refresh_data(self, silent=False, queue_if_busy=True):
        if self._dashboard_refresh_thread is not None:
            if not queue_if_busy:
                return
            self._refresh_requested = True
            self._pending_refresh_silent = (
                self._pending_refresh_silent and silent
            )
            return
        worker = _DashboardRefreshThread(self.api, self)
        worker.result_ready.connect(self._on_dashboard_refresh_result)
        worker.finished.connect(worker.deleteLater)
        self._dashboard_refresh_silent = silent
        self._dashboard_refresh_thread = worker
        worker.start()

    def _on_dashboard_refresh_result(self, data, error):
        self._dashboard_refresh_thread = None
        if error is not None:
            self.connection_status.setText('API disconnected')
            self.statusBar().showMessage(f'Backend unavailable: {error}')
            if not self._dashboard_refresh_silent:
                QMessageBox.warning(self, 'Backend unavailable', error)
        else:
            self.cameras = data['cameras']
            self.zones = data['zones']
            self.events = sorted(
                data['events'],
                key=lambda event: event.get('timestamp') or '',
                reverse=True,
            )
            self.stats = data['statistics']
            self.app_settings = data['settings']
            self.live_page.set_cameras(self.cameras)
            self.camera_page.set_cameras(self.cameras)
            self.zone_page.set_data(self.cameras, self.zones)
            current_index = self.pages.currentIndex()
            if current_index == 0:
                self.dashboard_page.set_data(self.stats, self.events)
            elif current_index == 1:
                self.live_page.set_events(self.events)
            elif current_index == 4:
                self.events_page.set_events(self.events)
            elif current_index == 5:
                self.statistics_page.set_data(self.stats, self.events)
            elif current_index == 6:
                self.settings_page.set_data(self.app_settings)
            self.connection_status.setText('API connected')
            self.statusBar().showMessage('Dashboard refreshed', 3000)

        if self._refresh_requested:
            silent = self._pending_refresh_silent
            self._refresh_requested = False
            self._pending_refresh_silent = True
            self.refresh_data(silent=silent)

    def _toggle_camera(self, camera):
        action = 'disconnect' if camera.get('status') == 'connected' else 'connect'
        self.api_tasks.submit(
            lambda: self.api.post(
                f"/api/cameras/{camera['id']}/{action}",
            ),
            lambda _result: self.refresh_data(silent=True),
            lambda error: QMessageBox.critical(
                self,
                'Camera operation failed',
                error,
            ),
        )

    def _on_monitoring_message(self, payload):
        kind = payload.get('type')
        if kind == 'frame' and payload.get('frame'):
            current_index = self.pages.currentIndex()
            if current_index not in {1, 3}:
                return
            image_data = payload['frame']
            camera_id = payload.get('camera_id')
            if current_index == 1:
                self.live_page.set_frame(
                    camera_id,
                    image_data,
                    payload.get('detections'),
                )
            else:
                self.zone_page.set_frame(camera_id, image_data)
        elif kind == 'detection_captured':
            if self.app_settings.get('alert_notifications', True):
                self.detection_sound.play()

    def _on_event_message(self, payload):
        if not payload.get('id'):
            return
        self.events = [
            event for event in self.events
            if event.get('id') != payload['id']
        ]
        timestamp = payload.get('timestamp') or ''
        insert_at = next(
            (
                index
                for index, event in enumerate(self.events)
                if (event.get('timestamp') or '') <= timestamp
            ),
            len(self.events),
        )
        self.events.insert(insert_at, payload)
        del self.events[500:]
        if self.pages.currentIndex() == 1:
            self.live_page.set_events(self.events)
        elif self.pages.currentIndex() == 0:
            self.dashboard_page.set_data(self.stats, self.events)

    def _on_monitoring_connection(self, connected, message):
        self.live_page.set_stream_status(connected, message)
        if not connected and message:
            self.statusBar().showMessage(f'Live stream disconnected: {message}')

    def _on_events_connection(self, connected, message):
        if not connected and message:
            self.statusBar().showMessage(f'Event stream disconnected: {message}')

    def open_event(self, event, autoplay=False):
        if not event:
            return
        dialog = EventDetailsDialog(
            event,
            self.api,
            self,
            autoplay=autoplay,
            api_tasks=self.api_tasks,
        )
        dialog.exec()

    def _save_base_url(self, value):
        candidate = value.rstrip('/')
        if not candidate.startswith(('http://', 'https://')):
            raise ValueError('Enter a valid HTTP or HTTPS API URL.')
        self.api.set_base_url(candidate)
        self.settings.setValue('api_base_url', candidate)
        self.settings_page.base_url.setText(candidate)
        self._open_streams()
        self.refresh_data(silent=True)

    def closeEvent(self, event):
        self.refresh_timer.stop()
        self._stop_streams()
        if self._dashboard_refresh_thread is not None:
            self._dashboard_refresh_thread.wait()
        self.api_tasks.wait()
        self.api.close()
        super().closeEvent(event)

