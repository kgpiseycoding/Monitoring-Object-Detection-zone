from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QUrl


APP_STYLESHEET = """
QWidget { background: #0b1220; color: #e5e7eb; font-size: 14px; }
QMainWindow, QDialog { background: #0b1220; }
QFrame#sidebar { background: #101a2d; border: 0; }
QPushButton, QToolButton, QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox,
QSlider, QTableWidget, QListWidget, QPlainTextEdit {
  background: #111b2e; border: 1px solid #263449; border-radius: 6px;
  padding: 8px 10px; color: #e5e7eb;
}
QPushButton:hover, QToolButton:hover { background: #1b2b43; }
QPushButton:checked { background: #2563eb; border-color: #3b82f6; }
QPushButton:disabled { color: #718096; }
QHeaderView::section {
  background: #111b2e; padding: 10px 8px; border: 0; font-weight: 600;
}
QTableWidget { gridline-color: #263449; alternate-background-color: #0f192a; }
QTableWidget::item { padding: 5px 7px; }
QTableWidget::item:selected, QListWidget::item:selected {
  background: #1d4ed8; color: white;
}
QListWidget::item { padding: 7px 8px; border-radius: 4px; }
QGroupBox { border: 1px solid #263449; border-radius: 8px;
  margin-top: 12px; padding: 12px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QCheckBox, QRadioButton { spacing: 8px; }
QToolTip { background: #172338; color: #f8fafc; border: 1px solid #475569; }
QScrollArea { border: 0; }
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
        if not data:
            self._pixmap = QPixmap()
            self.update()
            return
        image = QImage.fromData(data)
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


class EventDetailsDialog(QDialog):
    def __init__(self, event, api, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{event.get('object_name', 'Object')} {event.get('event_type', '')}")
        self.resize(720, 560)
        layout = QVBoxLayout(self)
        image = QLabel('Loading snapshot…')
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image.setMinimumHeight(340)
        layout.addWidget(image, 1)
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
        try:
            data = api.snapshot(event['id'])
            if data:
                pixmap = QPixmap()
                pixmap.loadFromData(data)
                image.setPixmap(
                    pixmap.scaled(
                        image.size(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    ),
                )
            else:
                image.setText('No captured image is available for this event.')
        except Exception as error:
            image.setText(f'Could not load snapshot: {error}')

