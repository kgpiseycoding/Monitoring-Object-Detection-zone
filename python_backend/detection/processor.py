import cv2
import numpy as np
import threading

from ultralytics import YOLO

from zones.geometry import detection_is_in_zone


class DetectionProcessor:
    def __init__(self):
        self.model = YOLO('yolo11n.pt')
        cascade_path = (
            cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        )
        self._face_cascade = cv2.CascadeClassifier(cascade_path)
        if self._face_cascade.empty():
            raise RuntimeError(f'Unable to load face detector: {cascade_path}')
        self._captures = {}
        self._capture_lock = threading.Lock()
        self._inference_lock = threading.Lock()

    def detect(self, camera_id: int, source_url: str):
        detections, _ = self.process(camera_id, source_url)
        return detections

    def process(self, camera_id: int, source_url: str, zones=None):
        frame = self._read_frame(camera_id, source_url)
        if frame is None:
            return [], None

        frame_height, frame_width = frame.shape[:2]
        with self._inference_lock:
            results = self.model.predict(
                source=frame,
                conf=0.35,
                imgsz=640,
                verbose=False,
            )

        face_detection_enabled = any(
            zone.get('enabled', True)
            and (
                not zone.get('selected_categories')
                or 'face' in zone['selected_categories']
            )
            for zone in zones or []
        )
        detections = []
        for result in results:
            for box in result.boxes:
                x1, y1, x2, y2 = map(float, box.xyxy[0].tolist())
                cls_index = int(box.cls[0])
                detection = {
                    'camera_id': camera_id,
                    'object_name': result.names[cls_index],
                    'confidence': round(float(box.conf[0]), 3),
                    'bbox': [x1, y1, x2, y2],
                    'center_normalized': [
                        (x1 + x2) / (2 * frame_width),
                        (y1 + y2) / (2 * frame_height),
                    ],
                    'tracking_id': None,
                }
                if any(
                    zone.get('enabled', True)
                    and zone.get('telegram_enabled', False)
                    and (
                        not zone.get('selected_categories')
                        or detection['object_name'] in zone['selected_categories']
                    )
                    and detection_is_in_zone(detection, zone)
                    for zone in zones or []
                ):
                    detection['_snapshot_jpeg'] = _encode_detection_crop(
                        frame,
                        x1,
                        y1,
                        x2,
                        y2,
                    )
                detections.append(detection)

        if face_detection_enabled:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self._face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(30, 30),
            )
            for x, y, width, height in faces:
                x1, y1 = float(x), float(y)
                x2, y2 = float(x + width), float(y + height)
                detection = {
                    'camera_id': camera_id,
                    'object_name': 'face',
                    'confidence': None,
                    'bbox': [x1, y1, x2, y2],
                    'center_normalized': [
                        (x1 + x2) / (2 * frame_width),
                        (y1 + y2) / (2 * frame_height),
                    ],
                    'tracking_id': None,
                }
                if any(
                    zone.get('enabled', True)
                    and zone.get('telegram_enabled', False)
                    and (
                        not zone.get('selected_categories')
                        or 'face' in zone['selected_categories']
                    )
                    and detection_is_in_zone(detection, zone)
                    for zone in zones or []
                ):
                    detection['_snapshot_jpeg'] = _encode_detection_crop(
                        frame,
                        x1,
                        y1,
                        x2,
                        y2,
                        padding=0.2,
                    )
                detections.append(detection)

        for detection in detections:
            x1, y1, x2, y2 = map(int, detection['bbox'])
            color = (74, 222, 128)
            label = detection['object_name']
            if detection['object_name'] != 'face':
                label += f" {detection['confidence'] * 100:.0f}%"
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(
                frame,
                label,
                (x1, max(y1 - 8, 18)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                color,
                2,
                cv2.LINE_AA,
            )

        for zone in zones or []:
            if not zone.get('enabled', True):
                continue
            coordinates = zone.get('coordinates', [])
            points = _zone_points(coordinates, zone.get('zone_type', 'rectangle'))
            if len(points) < 3:
                continue
            pixels = [
                (round(x * (frame_width - 1)), round(y * (frame_height - 1)))
                for x, y in points
            ]
            color = _zone_color(zone.get('color', '#4ADE80'))
            cv2.polylines(
                frame,
                [np.array(pixels, dtype=np.int32)],
                True,
                color,
                2,
            )
            cv2.putText(
                frame,
                zone.get('name', 'Zone'),
                pixels[0],
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2,
                cv2.LINE_AA,
            )

        encoded, jpeg = cv2.imencode(
            '.jpg',
            frame,
            [int(cv2.IMWRITE_JPEG_QUALITY), 65],
        )
        return detections, jpeg.tobytes() if encoded else None

    def _read_frame(self, camera_id: int, source_url: str):
        source = int(source_url) if source_url.isdecimal() else source_url
        with self._capture_lock:
            entry = self._captures.get(camera_id)
            if entry is None or entry[0] != source:
                if entry is not None:
                    entry[1].release()
                if isinstance(source, int):
                    capture = cv2.VideoCapture(source, cv2.CAP_AVFOUNDATION)
                else:
                    capture = cv2.VideoCapture(source)
                capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                if not capture.isOpened():
                    capture.release()
                    self._captures.pop(camera_id, None)
                    return None
                self._captures[camera_id] = (source, capture)
            capture = self._captures[camera_id][1]

        ok, frame = capture.read()
        if not ok:
            with self._capture_lock:
                capture.release()
                self._captures.pop(camera_id, None)
            return None
        return frame

    def release(self, camera_id: int):
        with self._capture_lock:
            entry = self._captures.pop(camera_id, None)
            if entry is not None:
                entry[1].release()

    def close(self):
        with self._capture_lock:
            entries = list(self._captures.values())
            self._captures.clear()
        for _, capture in entries:
            capture.release()


def _zone_points(coordinates, zone_type):
    if zone_type == 'rectangle' and len(coordinates) == 4:
        left, top, right, bottom = coordinates
        return [(left, top), (right, top), (right, bottom), (left, bottom)]
    if zone_type == 'polygon' and len(coordinates) >= 6 and len(coordinates) % 2 == 0:
        return list(zip(coordinates[::2], coordinates[1::2]))
    return []


def _zone_color(color):
    try:
        value = color.lstrip('#')
        if len(value) != 6:
            raise ValueError('Expected a six-digit hex color')
        red, green, blue = (int(value[i:i + 2], 16) for i in (0, 2, 4))
        return blue, green, red
    except (AttributeError, ValueError):
        return 128, 222, 74


def _encode_detection_crop(frame, x1, y1, x2, y2, padding=0):
    height, width = frame.shape[:2]
    padding_x = (x2 - x1) * padding
    padding_y = (y2 - y1) * padding
    left = max(0, min(int(x1 - padding_x), width - 1))
    top = max(0, min(int(y1 - padding_y), height - 1))
    right = max(left + 1, min(int(x2 + padding_x), width))
    bottom = max(top + 1, min(int(y2 + padding_y), height))
    encoded, image = cv2.imencode(
        '.jpg',
        frame[top:bottom, left:right],
        [int(cv2.IMWRITE_JPEG_QUALITY), 85],
    )
    return image.tobytes() if encoded else None
