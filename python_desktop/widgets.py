from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal, QTimer, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QSoundEffect
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


APP_STYLESHEET = """
QWidget {
  background: #0b1220;
  color: #e5e7eb;
  font-family: "Segoe UI", "SF Pro Text", "Helvetica Neue";
  font-size: 13px;
}
QMainWindow, QDialog { background: #0b1220; }
QStatusBar {
  background: #0b1220;
  border-top: 1px solid #1d2a3d;
  color: #94a3b8;
  min-height: 24px;
  padding: 2px 10px;
}
QFrame#sidebar {
  background: #101827;
  border-right: 1px solid #1d2a3d;
}
QListWidget#navigation {
  background: transparent;
  border: 0;
  outline: 0;
  padding: 8px;
}
QListWidget#navigation::item {
  background: transparent;
  border: 0;
  border-radius: 8px;
  color: #aab6c8;
  min-height: 38px;
  margin: 2px 4px;
  padding: 8px 12px;
}
QListWidget#navigation::item:hover { background: #172238; color: #f8fafc; }
QListWidget#navigation::item:selected {
  background: #1d4ed8;
  color: #ffffff;
  font-weight: 700;
}
QPushButton, QToolButton {
  background: #172238;
  border: 1px solid #26394f;
  border-radius: 7px;
  min-height: 28px;
  padding: 6px 12px;
  color: #e5e7eb;
}
QPushButton:hover, QToolButton:hover {
  background: #21324a;
  border-color: #3b82f6;
}
QPushButton:pressed { background: #1d4ed8; }
QPushButton:checked { background: #2563eb; border-color: #3b82f6; }
QPushButton:disabled { color: #64748b; background: #111827; }
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit,
QPlainTextEdit, QTableWidget, QListWidget {
  background: #111b2e;
  border: 1px solid #263449;
  border-radius: 7px;
  color: #e5e7eb;
  padding: 7px 9px;
  selection-background-color: #2563eb;
}
QComboBox { min-height: 28px; }
QComboBox::drop-down { border: 0; width: 24px; }
QDateEdit { min-height: 28px; }
QHeaderView::section {
  background: #121e31;
  color: #b9c5d6;
  border: 0;
  border-bottom: 1px solid #263449;
  border-right: 1px solid #1d2a3d;
  padding: 9px 8px;
  font-weight: 700;
  text-transform: uppercase;
}
QTableWidget {
  gridline-color: #1d2a3d;
  alternate-background-color: #0f192a;
  border: 1px solid #263449;
  outline: 0;
}
QTableWidget::item { padding: 6px 8px; }
QTableWidget::item:selected {
  background: #1d4ed8;
  color: #ffffff;
}
QListWidget::item:selected {
  background: #1d4ed8;
  color: #ffffff;
}
QScrollBar:vertical {
  background: #0b1220;
  width: 10px;
  margin: 0;
}
QScrollBar::handle:vertical {
  background: #263449;
  border-radius: 5px;
  min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: #3b4d64; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QGroupBox {
  background: #101827;
  border: 1px solid #263449;
  border-radius: 9px;
  margin-top: 12px;
  padding: 12px;
  font-weight: 700;
}
QGroupBox::title {
  subcontrol-origin: margin;
  left: 12px;
  padding: 0 5px;
  color: #cbd5e1;
}
QCheckBox, QRadioButton { spacing: 8px; }
QToolTip {
  background: #172338;
  color: #f8fafc;
  border: 1px solid #475569;
  border-radius: 4px;
  padding: 5px;
}
QScrollArea { border: 0; background: transparent; }
"""


class VideoCanvas(QWidget):
    zone_drawn = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 220)
        self.setMouseTracking(True)
        self._pixmap = QPixmap()
        self._zones = []
        self._mode = None
        self._points = []
        self._drag_start = None
        self._drag_end = None

    def set_frame(self, data):
        if data is None or (
            isinstance(data, (bytes, bytearray)) and not data
        ):
            self._pixmap = QPixmap()
            self.update()
            return
        image = data if isinstance(data, QImage) else QImage.fromData(data)
        if not image.isNull():
            self._pixmap = QPixmap.fromImage(image)
            self.update()

    def set_zones(self, zones):
        self._zones = list(zones)
        self.update()

    def set_drawing_mode(self, mode):
        self._mode = mode
        self._points.clear()
        self._drag_start = None
        self._drag_end = None
        self.setCursor(
            Qt.CursorShape.CrossCursor if mode else Qt.CursorShape.ArrowCursor,
        )
        self.update()

    @property
    def drawing_mode(self):
        return self._mode

    def clear_draft(self):
        self._points.clear()
        self._drag_start = None
        self._drag_end = None
        self.update()

    def draft_coordinates(self):
        if self._mode == 'rectangle' and self._drag_start and self._drag_end:
            first, second = self._drag_start, self._drag_end
            return [
                min(first.x(), second.x()),
                min(first.y(), second.y()),
                max(first.x(), second.x()),
                max(first.y(), second.y()),
            ]
        if self._mode == 'polygon' and len(self._points) >= 3:
            return [value for point in self._points for value in (point.x(), point.y())]
        return []

    def _image_rect(self):
        if self._pixmap.isNull():
            return QRectF()
        size = self._pixmap.size().scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
        )
        return QRectF(
            (self.width() - size.width()) / 2,
            (self.height() - size.height()) / 2,
            size.width(),
            size.height(),
        )

    def _normalized_point(self, position):
        image_rect = self._image_rect()
        if image_rect.isEmpty() or not image_rect.contains(position):
            return None
        return QPointF(
            max(0.0, min(1.0, (position.x() - image_rect.left()) / image_rect.width())),
            max(0.0, min(1.0, (position.y() - image_rect.top()) / image_rect.height())),
        )

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self._mode:
            return super().mousePressEvent(event)
        point = self._normalized_point(event.position())
        if point is None:
            return
        if self._mode == 'rectangle':
            self._drag_start = point
            self._drag_end = point
        else:
            self._points.append(point)
        self.update()

    def mouseMoveEvent(self, event):
        if self._mode == 'rectangle' and self._drag_start is not None:
            point = self._normalized_point(event.position())
            if point is not None:
                self._drag_end = point
                self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if (
            self._mode == 'rectangle'
            and event.button() == Qt.MouseButton.LeftButton
            and self._drag_start is not None
        ):
            point = self._normalized_point(event.position())
            if point is not None:
                self._drag_end = point
                self.zone_drawn.emit()
                self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform,
            True,
        )
        painter.fillRect(self.rect(), QColor('#05080e'))
        image_rect = self._image_rect()
        if not self._pixmap.isNull():
            painter.drawPixmap(image_rect, self._pixmap, self._pixmap.rect())
        for zone in self._zones:
            self._paint_zone(painter, image_rect, zone)
        if self._mode == 'rectangle' and self._drag_start and self._drag_end:
            first = self._map_point(image_rect, self._drag_start)
            second = self._map_point(image_rect, self._drag_end)
            painter.setPen(QPen(QColor('#60a5fa'), 2, Qt.PenStyle.DashLine))
            painter.drawRect(QRectF(first, second).normalized())
        elif self._mode == 'polygon' and self._points:
            painter.setPen(QPen(QColor('#60a5fa'), 2, Qt.PenStyle.DashLine))
            points = [self._map_point(image_rect, point) for point in self._points]
            for first, second in zip(points, points[1:]):
                painter.drawLine(first, second)
            for point in points:
                painter.drawEllipse(point, 4, 4)

    @staticmethod
    def _map_point(image_rect, point):
        return QPointF(
            image_rect.left() + point.x() * image_rect.width(),
            image_rect.top() + point.y() * image_rect.height(),
        )

    def _paint_zone(self, painter, image_rect, zone):
        if not zone.get('enabled', True):
            return
        coords = zone.get('coordinates') or []
        if zone.get('zone_type') == 'rectangle' and len(coords) == 4:
            points = [
                QPointF(coords[0], coords[1]),
                QPointF(coords[2], coords[3]),
            ]
        elif zone.get('zone_type') == 'polygon' and len(coords) >= 6:
            points = [
                QPointF(coords[index], coords[index + 1])
                for index in range(0, len(coords), 2)
            ]
        else:
            return
        mapped = [self._map_point(image_rect, point) for point in points]
        color = QColor(zone.get('color', '#4ADE80'))
        painter.setPen(QPen(color, 2))
        if zone.get('zone_type') == 'rectangle':
            painter.drawRect(QRectF(mapped[0], mapped[1]).normalized())
        else:
            for first, second in zip(mapped, mapped[1:] + mapped[:1]):
                painter.drawLine(first, second)
        if mapped:
            painter.setPen(color)
            painter.drawText(mapped[0].x() + 4, mapped[0].y() - 6, zone.get('name', 'Zone'))


class DetectionSound:
    def __init__(self):
        self._effect = QSoundEffect()
        sound_path = Path(__file__).parent / 'assets' / 'sounds' / 'detection_alert.wav'
        self._effect.setSource(QUrl.fromLocalFile(str(sound_path)))
        self._effect.setVolume(1.0)

    def play(self):
        self._effect.play()


class SnapshotPreviewDialog(QDialog):
    def __init__(self, pixmap, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Captured subject')
        self._source_pixmap = QPixmap(pixmap)
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(900, 700)
        else:
            available = screen.availableGeometry()
            self.resize(
                min(980, round(available.width() * 0.9)),
                min(850, round(available.height() * 0.9)),
            )
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setMinimumSize(320, 240)
        layout = QVBoxLayout(self)
        layout.addWidget(self.image, 1)
        self._update_image()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_image()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_image()

    def _update_image(self):
        if self._source_pixmap.isNull():
            return
        self.image.setPixmap(
            self._source_pixmap.scaled(
                self.image.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ),
        )


class EventDetailsDialog(QDialog):
    def __init__(
        self,
        event,
        api,
        parent=None,
        autoplay=False,
        api_tasks=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"{event.get('object_name', 'Object')} {event.get('event_type', '')}")
        has_video = bool(event.get('video_path'))
        self._autoplay = autoplay and has_video
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(900, 760 if has_video else 560)
        else:
            available = screen.availableGeometry()
            self.resize(
                min(980, round(available.width() * 0.9)),
                min(850, round(available.height() * 0.9)),
            )
        layout = QVBoxLayout(self)
        image = QLabel('Loading snapshot…')
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image.setMinimumHeight(260 if has_video else 340)
        self.snapshot_image = image
        self.snapshot_pixmap = QPixmap()
        layout.addWidget(image, 2 if has_video else 1)
        self.view_snapshot_button = QPushButton('Enlarge image')
        self.view_snapshot_button.setEnabled(False)
        self.view_snapshot_button.clicked.connect(self._show_snapshot)
        if has_video:
            self.video = QVideoWidget()
            self.video.setMinimumHeight(180)
            layout.addWidget(self.video, 1)
            self.media_player = QMediaPlayer(self)
            self.audio_output = QAudioOutput(self)
            self.audio_output.setVolume(0)
            self.media_player.setAudioOutput(self.audio_output)
            self.media_player.setVideoOutput(self.video)
            self.media_player.setSource(
                QUrl(api.video_url(event['id'])),
            )
            video_controls = QHBoxLayout()
            video_controls.addWidget(self.view_snapshot_button)
            video_controls.addStretch(1)
            self.play_video_button = QPushButton('Play video clip')
            self.play_video_button.clicked.connect(self._toggle_video)
            video_controls.addWidget(self.play_video_button)
            layout.addLayout(video_controls)
        else:
            image_controls = QHBoxLayout()
            image_controls.addStretch(1)
            image_controls.addWidget(self.view_snapshot_button)
            layout.addLayout(image_controls)
        form = QFormLayout()
        for label, key in (
            ('Camera', 'camera_name'),
            ('Zone', 'zone_name'),
            ('Event ID', 'id'),
            ('Time', 'timestamp'),
            ('Confidence', 'confidence'),
            ('Tracking ID', 'tracking_id'),
        ):
            value = event.get(key, '')
            if key == 'confidence':
                value = f'{float(value or 0) * 100:.0f}%' if value else 'Not available'
            form.addRow(label, QLabel(str(value)))
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        if api_tasks is None:
            try:
                self._set_snapshot(api.snapshot(event['id']))
            except Exception as error:
                self._snapshot_failed(str(error))
        else:
            api_tasks.submit(
                lambda: api.snapshot(event['id']),
                self._set_snapshot,
                self._snapshot_failed,
            )

    def _set_snapshot(self, data):
        if not data:
            self.snapshot_image.setText(
                'No captured image is available for this event.',
            )
            return
        pixmap = QPixmap()
        pixmap.loadFromData(data)
        self.snapshot_pixmap = pixmap
        self.view_snapshot_button.setEnabled(not pixmap.isNull())
        self._update_snapshot_image()

    def _snapshot_failed(self, error):
        self.snapshot_image.setText(f'Could not load snapshot: {error}')

    def showEvent(self, event):
        super().showEvent(event)
        self._update_snapshot_image()
        if self._autoplay:
            self._autoplay = False
            self.play_video_button.setText('Pause video')
            QTimer.singleShot(0, self.media_player.play)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_snapshot_image()

    def _update_snapshot_image(self):
        if self.snapshot_pixmap.isNull():
            return
        self.snapshot_image.setPixmap(
            self.snapshot_pixmap.scaled(
                self.snapshot_image.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ),
        )

    def _show_snapshot(self):
        if self.snapshot_pixmap.isNull():
            return
        dialog = SnapshotPreviewDialog(self.snapshot_pixmap, self)
        dialog.exec()

    def _toggle_video(self):
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
            self.play_video_button.setText('Resume video')
        else:
            self.media_player.play()
            self.play_video_button.setText('Pause video')

