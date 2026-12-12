import logging
import os
import sys
import threading
from pathlib import Path

import cv2
import numpy as np

from zones.geometry import detection_is_in_zone

_FACE_DETECTION_MAX_DIMENSION = 960
_FACE_DETECTION_MIN_SIZE = 32
_DETECTION_IMAGE_SIZE = 512
logger = logging.getLogger(__name__)


def _select_inference_device():
    import torch

    if torch.cuda.is_available():
        return 'cuda'
    mps = getattr(torch.backends, 'mps', None)
    if mps is not None and mps.is_available():
        return 'mps'
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    return 'cpu'


def _load_yolo(model_path):
    from ultralytics import YOLO

    return YOLO(model_path)


def _model_path():
    if getattr(sys, 'frozen', False):
        model_directory = Path(sys._MEIPASS) / 'python_backend'
    else:
        model_directory = Path(__file__).resolve().parents[1]
    model_path = model_directory / 'yolo11n.pt'
    if not model_path.is_file():
        raise FileNotFoundError(f'YOLO model file is missing: {model_path}')
    return str(model_path)


class _CameraCapture:
    def __init__(self, source, capture):
        self.source = source
        self.capture = capture
        self.latest_frame = None
        try:
            reported_fps = float(capture.get(cv2.CAP_PROP_FPS))
        except (TypeError, ValueError, cv2.error):
            reported_fps = 0.0
        self.frames_per_second = (
            reported_fps if 1 <= reported_fps <= 120 else 10.0
        )
        self.stop_event = threading.Event()
        self.frame_ready = threading.Event()
        self.thread = None


class DetectionProcessor:
    def __init__(self):
        self.model = None
        self._device = None
        if sys.platform == 'win32':
            cv2.setNumThreads(1)
        cascade_path = (
            cv2.data.haarcascades + 'haarcascade_frontalface_alt2.xml'
        )
        self._face_cascade = cv2.CascadeClassifier(cascade_path)
        if self._face_cascade.empty():
            raise RuntimeError(f'Unable to load face detector: {cascade_path}')
        profile_cascade_path = (
            cv2.data.haarcascades + 'haarcascade_profileface.xml'
        )
        self._profile_face_cascade = cv2.CascadeClassifier(
            profile_cascade_path
        )
        if self._profile_face_cascade.empty():
            raise RuntimeError(
                f'Unable to load face detector: {profile_cascade_path}'
            )
        self._captures = {}
        self._processed_raw_frames = {}
        self._capture_lock = threading.Lock()
        self._inference_lock = threading.Lock()
        self._frame_callback = None

    def _ensure_model(self):
        if self.model is None:
            self.model = _load_yolo(_model_path())
            self._device = _select_inference_device()

    def set_frame_callback(self, callback):
        self._frame_callback = callback

    def frame_rate(self, camera_id):
        with self._capture_lock:
            entry = self._captures.get(camera_id)
            return entry.frames_per_second if entry is not None else 10.0

    def raw_frame_for_last_detection(self, camera_id):
        frame = getattr(self, '_processed_raw_frames', {}).get(camera_id)
        return frame.copy() if frame is not None else None

    def latest_frame(self, camera_id):
        with self._capture_lock:
            entry = self._captures.get(camera_id)
            frame = entry.latest_frame if entry is not None else None
            return frame.copy() if frame is not None else None

    @staticmethod
    def _person_for_face(face_bbox, detections):
        x1, y1, x2, y2 = face_bbox
        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2
        matching_people = []
        for detection in detections:
            if detection.get('object_name') != 'person':
                continue
            person_bbox = detection.get('bbox')
            if (
                person_bbox
                and len(person_bbox) == 4
                and person_bbox[0] <= center_x <= person_bbox[2]
                and person_bbox[1] <= center_y <= person_bbox[3]
            ):
                area = (
                    (person_bbox[2] - person_bbox[0])
                    * (person_bbox[3] - person_bbox[1])
                )
                matching_people.append((area, detection))
        if not matching_people:
            return None
        return min(matching_people, key=lambda match: match[0])[1]

    @staticmethod
    def _person_zone_center(person_bbox, frame_width, frame_height):
        x1, _y1, x2, y2 = person_bbox
        return [
            min(1.0, max(0.0, (x1 + x2) / (2 * frame_width))),
            min(1.0, max(0.0, y2 / frame_height)),
        ]

    def detect(self, camera_id: int, source_url: str):
        detections, _ = self.process(camera_id, source_url)
        return detections

    def process(
        self,
        camera_id: int,
        source_url: str,
        zones=None,
        confidence_threshold=0.25,
        encode_frame=True,
    ):
        frame = self._read_frame(camera_id, source_url)
        if frame is None:
            getattr(self, '_processed_raw_frames', {}).pop(camera_id, None)
            return [], None

        raw_frames = getattr(self, '_processed_raw_frames', None)
        if raw_frames is not None:
            raw_frames[camera_id] = frame.copy()
        frame_height, frame_width = frame.shape[:2]
        with self._inference_lock:
            self._ensure_model()
            results = self.model.predict(
                source=frame,
                conf=confidence_threshold,
                imgsz=_DETECTION_IMAGE_SIZE,
                device=getattr(self, '_device', None) or 'cpu',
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
                if detection['object_name'] == 'person':
                    detection['center_normalized'] = self._person_zone_center(
                        detection['bbox'],
                        frame_width,
                        frame_height,
                    )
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
                        padding=0.3 if detection['object_name'] == 'person' else 0.15,
                    )
                detections.append(detection)

        if face_detection_enabled:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            detection_scale = min(
                1.0,
                _FACE_DETECTION_MAX_DIMENSION / max(frame_width, frame_height),
            )
            face_detection_width = max(1, round(frame_width * detection_scale))
            face_detection_height = max(1, round(frame_height * detection_scale))
            scale_x = frame_width / face_detection_width
            scale_y = frame_height / face_detection_height
            if detection_scale < 1:
                gray = cv2.resize(
                    gray,
                    (face_detection_width, face_detection_height),
                    interpolation=cv2.INTER_AREA,
                )
            face_detection_options = {
                'scaleFactor': 1.08,
                'minNeighbors': 5,
                'minSize': (
                    max(1, round(_FACE_DETECTION_MIN_SIZE / scale_x)),
                    max(1, round(_FACE_DETECTION_MIN_SIZE / scale_y)),
                ),
            }
            frontal_faces = self._face_cascade.detectMultiScale(
                gray,
                **face_detection_options,
            )
            profile_faces = self._profile_face_cascade.detectMultiScale(
                gray,
                **face_detection_options,
            )
            flipped_profile_faces = self._profile_face_cascade.detectMultiScale(
                cv2.flip(gray, 1),
                **face_detection_options,
            )
            faces = _deduplicate_face_boxes(
                [
                    *frontal_faces,
                    *profile_faces,
                    *[
                        (
                            face_detection_width - x - width,
                            y,
                            width,
                            height,
                        )
                        for x, y, width, height in flipped_profile_faces
                    ],
                ]
            )
            for x, y, width, height in faces:
                x1, y1 = float(round(x * scale_x)), float(round(y * scale_y))
                x2 = float(round((x + width) * scale_x))
                y2 = float(round((y + height) * scale_y))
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
                person = self._person_for_face(
                    detection['bbox'],
                    detections,
                )
                if person is None:
                    continue
                detection['center_normalized'] = self._person_zone_center(
                    person['bbox'],
                    frame_width,
                    frame_height,
                )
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
                        padding=0.35,
                    )
                detections.append(detection)

        for detection in detections:
            detection['in_alert_zone'] = any(
                zone.get('enabled', True)
                and zone.get('alert_enabled', True)
                and (
                    not zone.get('selected_categories')
                    or detection['object_name'] in zone['selected_categories']
                )
                and detection_is_in_zone(detection, zone)
                for zone in zones or []
            )
        if not encode_frame:
            return detections, None
        annotate_frame(frame, detections, zones)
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
            if entry is None or entry.source != source:
                if entry is not None:
                    entry.stop_event.set()
                if isinstance(source, int):
                    if sys.platform == 'win32':
                        capture = cv2.VideoCapture(source, cv2.CAP_DSHOW)
                    elif sys.platform == 'darwin':
                        capture = cv2.VideoCapture(source, cv2.CAP_AVFOUNDATION)
                    else:
                        capture = cv2.VideoCapture(source)
                elif source.lower().startswith(('rtsp://', 'rtsps://')):
                    os.environ.setdefault(
                        'OPENCV_FFMPEG_CAPTURE_OPTIONS',
                        'rtsp_transport;tcp',
                    )
                    capture = cv2.VideoCapture(
                        source,
                        cv2.CAP_FFMPEG,
                        [
                            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                            5000,
                            cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                            5000,
                        ],
                    )
                else:
                    capture = cv2.VideoCapture(source)
                capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                if not capture.isOpened():
                    capture.release()
                    self._captures.pop(camera_id, None)
                    return None
                entry = _CameraCapture(source, capture)
                self._captures[camera_id] = entry
                entry.thread = threading.Thread(
                    target=self._capture_frames,
                    args=(camera_id, entry),
                    daemon=True,
                )
                entry.thread.start()

        entry.frame_ready.wait(timeout=1)
        with self._capture_lock:
            if self._captures.get(camera_id) is not entry:
                return None
            if not entry.thread.is_alive():
                self._captures.pop(camera_id, None)
                entry.stop_event.set()
                return None
            frame = entry.latest_frame
        return frame.copy() if frame is not None else None

    def _capture_frames(self, camera_id: int, entry: _CameraCapture):
        try:
            while not entry.stop_event.is_set():
                ok, frame = entry.capture.read()
                with self._capture_lock:
                    if entry.stop_event.is_set():
                        return
                    if self._captures.get(camera_id) is not entry:
                        return
                    if not ok:
                        entry.latest_frame = None
                        entry.frame_ready.set()
                        self._captures.pop(camera_id, None)
                        return
                    entry.latest_frame = frame
                    entry.frame_ready.set()
                callback = getattr(self, '_frame_callback', None)
                if callback is not None:
                    try:
                        callback(camera_id, frame)
                    except Exception:
                        logger.exception(
                            'Could not record a captured frame for camera %s.',
                            camera_id,
                        )
        finally:
            entry.capture.release()

    def release(self, camera_id: int):
        with self._capture_lock:
            entry = self._captures.pop(camera_id, None)
            getattr(self, '_processed_raw_frames', {}).pop(camera_id, None)
            if entry is not None:
                entry.stop_event.set()
        if (
            entry is not None
            and entry.thread is not None
            and entry.thread is not threading.current_thread()
        ):
            entry.thread.join(timeout=1)

    def close(self):
        with self._capture_lock:
            entries = list(self._captures.values())
            self._captures.clear()
            getattr(self, '_processed_raw_frames', {}).clear()
            for entry in entries:
                entry.stop_event.set()
        for entry in entries:
            if (
                entry.thread is not None
                and entry.thread is not threading.current_thread()
            ):
                entry.thread.join(timeout=1)


def _zone_points(coordinates, zone_type):
    if zone_type == 'rectangle' and len(coordinates) == 4:
        left, top, right, bottom = coordinates
        return [(left, top), (right, top), (right, bottom), (left, bottom)]
    if zone_type == 'polygon' and len(coordinates) >= 6 and len(coordinates) % 2 == 0:
        return list(zip(coordinates[::2], coordinates[1::2]))
    return []


def annotate_frame(frame, detections, zones):
    frame_height, frame_width = frame.shape[:2]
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
    return frame


def _deduplicate_face_boxes(boxes):
    unique_boxes = []
    for box in boxes:
        x, y, width, height = map(int, box)
        if not any(
            _face_box_iou((x, y, width, height), existing) >= 0.3
            for existing in unique_boxes
        ):
            unique_boxes.append((x, y, width, height))
    return unique_boxes


def _face_box_iou(first, second):
    first_x, first_y, first_width, first_height = first
    second_x, second_y, second_width, second_height = second
    left = max(first_x, second_x)
    top = max(first_y, second_y)
    right = min(first_x + first_width, second_x + second_width)
    bottom = min(first_y + first_height, second_y + second_height)
    intersection = max(0, right - left) * max(0, bottom - top)
    union = (
        first_width * first_height
        + second_width * second_height
        - intersection
    )
    return intersection / union if union else 0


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
        [int(cv2.IMWRITE_JPEG_QUALITY), 95],
    )
    return image.tobytes() if encoded else None
