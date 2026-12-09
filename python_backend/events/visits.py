from datetime import datetime
import logging
from pathlib import Path
import threading
import time

import cv2

from config.settings import VIDEO_DIR
from events.store import EventStore
from zones.geometry import detection_is_in_zone

logger = logging.getLogger(__name__)

_DUPLICATE_TRACK_GRACE_SECONDS = 1.0
_DUPLICATE_BOX_OVERLAP_THRESHOLD = 0.65


class ZoneVisitManager:
    def __init__(
        self,
        event_store=None,
        video_dir=None,
        lost_detection_grace=5.0,
        zone_exit_grace=0.5,
        writer_factory=None,
        frames_per_second=10.0,
    ):
        self.event_store = event_store or EventStore()
        self.video_dir = Path(video_dir or VIDEO_DIR)
        self.lost_detection_grace = lost_detection_grace
        self.zone_exit_grace = zone_exit_grace
        self.writer_factory = writer_factory or self._create_writer
        self.frames_per_second = frames_per_second
        self._active = {}
        self._zone_recordings = {}
        self._recording_lock = threading.RLock()

    def process_frame(
        self,
        camera_id,
        camera_name,
        zones,
        detections,
        frame,
        now=None,
        frames_per_second=None,
        snapshot_frame=None,
    ):
        with self._recording_lock:
            return self._process_frame(
                camera_id,
                camera_name,
                zones,
                detections,
                frame,
                now,
                frames_per_second,
                snapshot_frame,
            )

    def _process_frame(
        self,
        camera_id,
        camera_name,
        zones,
        detections,
        frame,
        now,
        frames_per_second,
        snapshot_frame,
    ):
        current_time = time.monotonic() if now is None else now
        if frame is None and snapshot_frame is None:
            for visit_key, visit in self._active.items():
                if visit_key[0] == camera_id:
                    visit['last_seen'] = current_time
                    visit.pop('outside_since', None)
            return [], []
        if snapshot_frame is None:
            snapshot_frame = frame
        enabled_zones = {
            zone['id']: zone
            for zone in zones
            if zone.get('enabled', True)
        }
        inside_visits = set()
        observed_visit_keys = set()
        events = []
        media = []
        recording_subjects = {}

        for detection in detections:
            if detection.get('_track_confirmed') is False:
                continue
            track_id = detection.get('track_id')
            if track_id is None:
                continue
            for zone in enabled_zones.values():
                selected_categories = zone.get('selected_categories') or []
                visit_key = (camera_id, zone['id'], track_id)
                visit = self._active.get(visit_key)
                if visit is None:
                    visit_key = self._find_matching_visit(
                        camera_id,
                        zone['id'],
                        detection,
                        current_time,
                    ) or visit_key
                    visit = self._active.get(visit_key)
                if visit is None and selected_categories and (
                    detection['object_name'] not in selected_categories
                ):
                    continue
                if visit is not None:
                    observed_visit_keys.add(visit_key)
                if not detection_is_in_zone(detection, zone):
                    continue

                zone_key = (camera_id, zone['id'])
                recording_subjects.setdefault(zone_key, {})[visit_key[2]] = {
                    'bbox': detection.get('bbox'),
                    'object_name': (
                        visit['object_name']
                        if visit is not None
                        else detection['object_name']
                    ),
                    'confidence': detection.get('confidence'),
                }
                inside_visits.add(visit_key)
                if visit is not None:
                    visit['last_seen'] = current_time
                    visit.pop('outside_since', None)
                    visit['bbox'] = detection.get('bbox')
                    visit['last_snapshot'] = self._encode_subject_snapshot(
                        snapshot_frame,
                        self._snapshot_subject_detection(
                            detection,
                            detections,
                        ),
                    )
                    continue

                snapshot_subject = self._snapshot_subject_detection(
                    detection,
                    detections,
                )
                subject_snapshot = self._encode_subject_snapshot(
                    snapshot_frame,
                    snapshot_subject,
                )
                timestamp = datetime.utcnow().isoformat()
                payload = self._event_payload(
                    camera_id,
                    zone,
                    camera_name,
                    detection,
                    'ENTER',
                    timestamp,
                )
                saved_event = self.event_store.add_event(
                    payload,
                    snapshot_bytes=subject_snapshot,
                )
                payload.update(saved_event)
                payload['camera_name'] = camera_name
                payload['zone_name'] = zone['name']
                self._active[visit_key] = {
                    'camera_name': camera_name,
                    'zone_name': zone['name'],
                    'object_name': detection['object_name'],
                    'tracking_id': track_id,
                    'confidence': detection.get('confidence') or 0.0,
                    'bbox': detection.get('bbox'),
                    'last_snapshot': subject_snapshot,
                    'last_seen': current_time,
                }
                recording = self._zone_recordings.get(zone_key)
                if recording is None:
                    media.extend(
                        self._start_zone_recording(
                            zone_key,
                            saved_event['id'],
                            frame,
                            subject_snapshot,
                            payload,
                            zone,
                            detection,
                            frames_per_second,
                        ),
                    )
                else:
                    recording['event_ids'].append(saved_event['id'])
                events.append(payload)

        for zone_key, recording in self._zone_recordings.items():
            if zone_key[0] == camera_id:
                subjects = list(
                    recording_subjects.get(zone_key, {}).values(),
                )
                recording['subjects'] = subjects
                if subjects:
                    recording['last_subjects'] = subjects

        for visit_key, visit in list(self._active.items()):
            if visit_key[0] != camera_id:
                continue

            if visit_key in inside_visits:
                continue
            if visit_key in observed_visit_keys:
                outside_since = visit.setdefault('outside_since', current_time)
                should_exit = (
                    current_time - outside_since >= self.zone_exit_grace
                )
            else:
                should_exit = (
                    current_time - visit['last_seen']
                    >= self.lost_detection_grace
                )
            if not should_exit:
                continue

            closed_events, closed_media = self._close_visit(
                visit_key,
                visit,
                'EXIT',
            )
            events.extend(closed_events)
            media.extend(closed_media)

        completed_events, completed_media = self._finish_empty_zone_recordings(
            camera_id,
        )
        events.extend(completed_events)
        media.extend(completed_media)

        unique_events = {}
        for event in events:
            unique_events[event['id']] = event
        return list(unique_events.values()), media

    def _find_matching_visit(
        self,
        camera_id,
        zone_id,
        detection,
        current_time,
    ):
        matches = []
        for visit_key, visit in self._active.items():
            if (
                visit_key[0] != camera_id
                or visit_key[1] != zone_id
                or visit['object_name'] != detection['object_name']
                or current_time - visit['last_seen']
                > _DUPLICATE_TRACK_GRACE_SECONDS
            ):
                continue
            overlap = self._overlap_of_smaller_box(
                visit.get('bbox'),
                detection.get('bbox'),
            )
            if overlap >= _DUPLICATE_BOX_OVERLAP_THRESHOLD:
                matches.append((overlap, visit_key))
        return max(matches, default=(None, None))[1]

    @staticmethod
    def _overlap_of_smaller_box(first, second):
        if not first or not second or len(first) != 4 or len(second) != 4:
            return 0.0
        try:
            first_left, first_top, first_right, first_bottom = map(float, first)
            second_left, second_top, second_right, second_bottom = map(float, second)
        except (TypeError, ValueError):
            return 0.0
        first_area = max(0.0, first_right - first_left) * max(
            0.0,
            first_bottom - first_top,
        )
        second_area = max(0.0, second_right - second_left) * max(
            0.0,
            second_bottom - second_top,
        )
        smaller_area = min(first_area, second_area)
        if smaller_area == 0:
            return 0.0
        intersection_width = max(
            0.0,
            min(first_right, second_right) - max(first_left, second_left),
        )
        intersection_height = max(
            0.0,
            min(first_bottom, second_bottom) - max(first_top, second_top),
        )
        return intersection_width * intersection_height / smaller_area

    def close_camera(self, camera_id):
        with self._recording_lock:
            return self._close_camera(camera_id)

    def _close_camera(self, camera_id):
        events = []
        media = []
        for visit_key in list(self._active):
            if visit_key[0] != camera_id:
                continue
            self._active.pop(visit_key, None)

        for zone_key in list(self._zone_recordings):
            if zone_key[0] != camera_id:
                continue
            updated_events, closed_media = self._finish_zone_recording(zone_key)
            events.extend(updated_events)
            media.extend(closed_media)
        return events, media

    def close_all(self):
        events = []
        for camera_id in {key[0] for key in self._active}:
            updated, _media = self.close_camera(camera_id)
            events.extend(updated)
        return events

    def record_camera_frame(self, camera_id, frame):
        with self._recording_lock:
            for zone_key, recording in tuple(self._zone_recordings.items()):
                if zone_key[0] == camera_id:
                    self._write_recording_frame(recording, frame)

    def _start_zone_recording(
        self,
        zone_key,
        event_id,
        frame,
        entry_snapshot,
        event,
        zone,
        detection,
        frames_per_second,
    ):
        subject = {
            'bbox': detection.get('bbox'),
            'object_name': detection['object_name'],
            'confidence': detection.get('confidence'),
        }
        recording = {
            'event_ids': [event_id],
            'video_path': None,
            'writer': None,
            'frames_per_second': frames_per_second or self.frames_per_second,
            'subjects': [subject],
            'last_subjects': [subject],
            'camera_name': event['camera_name'],
            'zone_name': zone['name'],
            'object_name': event['object_name'],
            'telegram_enabled': zone.get('telegram_enabled', False),
            'last_exit_snapshot': None,
            'last_exit_event': event,
        }
        self._zone_recordings[zone_key] = recording
        if frame is not None:
            height, width = frame.shape[:2]
            path = self.video_dir / f'zone_{event_id}.mp4'
            self._open_zone_writer(
                recording,
                str(path),
                self._annotate_subjects(frame, [subject]),
                (width, height),
            )

        if recording['telegram_enabled'] and entry_snapshot:
            return [{
                'type': 'photo',
                'data': entry_snapshot,
                'caption': self._caption(event),
            }]
        return []

    def _open_zone_writer(self, recording, path, frame, size):
        try:
            self.video_dir.mkdir(parents=True, exist_ok=True)
            writer = self.writer_factory(
                path,
                recording['frames_per_second'],
                size,
            )
            if not writer.isOpened():
                writer.release()
                raise RuntimeError(f'Could not open video writer for {path}')
            recording['video_path'] = Path(path).name
            recording['writer'] = writer
            writer.write(frame)
        except Exception:
            writer = recording.pop('writer', None)
            if writer is not None:
                writer.release()
            recording['video_path'] = None
            logger.exception(
                'Could not start recording for zone %s.',
                recording['zone_name'],
            )

    @staticmethod
    def _write_recording_frame(recording, frame):
        writer = recording.get('writer')
        if writer is None:
            return
        try:
            subjects = (
                recording.get('subjects')
                or recording.get('last_subjects', ())
            )
            writer.write(
                ZoneVisitManager._annotate_subjects(
                    frame,
                    subjects,
                ),
            )
        except Exception:
            logger.exception(
                'Could not write video frame for zone %s.',
                recording['zone_name'],
            )
            writer.release()
            recording.pop('writer', None)
            recording['video_path'] = None

    @staticmethod
    def _annotate_subjects(frame, subjects):
        if not subjects:
            return frame

        annotated = frame.copy()
        height, width = annotated.shape[:2]
        for subject in subjects:
            bbox = subject.get('bbox')
            if not bbox or len(bbox) != 4:
                continue
            x1, y1, x2, y2 = (round(float(value)) for value in bbox)
            x1 = max(0, min(width - 1, x1))
            y1 = max(0, min(height - 1, y1))
            x2 = max(0, min(width - 1, x2))
            y2 = max(0, min(height - 1, y2))
            if x2 <= x1 or y2 <= y1:
                continue

            color = (74, 222, 128)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            label = subject.get('object_name', 'subject')
            confidence = subject.get('confidence')
            if confidence is not None:
                label += f' {float(confidence) * 100:.0f}%'
            cv2.putText(
                annotated,
                label,
                (x1, max(y1 - 8, 18)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                color,
                2,
                cv2.LINE_AA,
            )
        return annotated

    @staticmethod
    def _crop_subject_frame(frame, subjects, padding=0.35):
        if frame is None or not subjects:
            return None

        height, width = frame.shape[:2]
        boxes = []
        for subject in subjects:
            bbox = subject.get('bbox')
            if not bbox or len(bbox) != 4:
                continue
            try:
                x1, y1, x2, y2 = (float(value) for value in bbox)
            except (TypeError, ValueError):
                continue
            x1 = max(0.0, min(float(width), x1))
            y1 = max(0.0, min(float(height), y1))
            x2 = max(0.0, min(float(width), x2))
            y2 = max(0.0, min(float(height), y2))
            if x2 > x1 and y2 > y1:
                boxes.append((x1, y1, x2, y2))

        if not boxes:
            return None

        subject_left = min(box[0] for box in boxes)
        subject_top = min(box[1] for box in boxes)
        subject_right = max(box[2] for box in boxes)
        subject_bottom = max(box[3] for box in boxes)
        padding_x = max(8, round((subject_right - subject_left) * padding))
        padding_y = max(8, round((subject_bottom - subject_top) * padding))
        left = max(0, int(subject_left - padding_x))
        top = max(0, int(subject_top - padding_y))
        right = min(width, int(subject_right + padding_x))
        bottom = min(height, int(subject_bottom + padding_y))
        if right <= left or bottom <= top:
            return None
        return frame[top:bottom, left:right].copy()

    @staticmethod
    def _snapshot_subject_detection(detection, detections):
        if detection.get('object_name') != 'face':
            return detection

        bbox = detection.get('bbox')
        if not bbox or len(bbox) != 4:
            return detection
        try:
            x1, y1, x2, y2 = (float(value) for value in bbox)
        except (TypeError, ValueError):
            return detection
        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2
        matching_people = []
        for candidate in detections:
            if candidate.get('object_name') != 'person':
                continue
            person_bbox = candidate.get('bbox')
            if not person_bbox or len(person_bbox) != 4:
                continue
            try:
                left, top, right, bottom = (
                    float(value) for value in person_bbox
                )
            except (TypeError, ValueError):
                continue
            if left <= center_x <= right and top <= center_y <= bottom:
                matching_people.append(
                    ((right - left) * (bottom - top), person_bbox),
                )

        if not matching_people:
            return detection
        _, person_bbox = min(matching_people, key=lambda match: match[0])
        return {**detection, 'bbox': person_bbox}

    @staticmethod
    def _encode_subject_snapshot(frame, subject):
        cropped = ZoneVisitManager._crop_subject_frame(
            frame,
            [subject],
            padding=0.5,
        )
        if cropped is None:
            return None
        encoded, jpeg = cv2.imencode(
            '.jpg',
            cropped,
            [int(cv2.IMWRITE_JPEG_QUALITY), 90],
        )
        return jpeg.tobytes() if encoded else None

    def _finish_empty_zone_recordings(self, camera_id):
        events = []
        media = []
        for zone_key in list(self._zone_recordings):
            if zone_key[0] != camera_id:
                continue
            if any(key[:2] == zone_key for key in self._active):
                continue
            updated_events, closed_media = self._finish_zone_recording(zone_key)
            events.extend(updated_events)
            media.extend(closed_media)
        return events, media

    def _finish_zone_recording(self, zone_key):
        recording = self._zone_recordings.pop(zone_key)
        writer = recording.pop('writer', None)
        if writer is not None:
            writer.release()

        video_path = recording.get('video_path')
        if video_path:
            path = self.video_dir / video_path
            if not path.is_file() or path.stat().st_size == 0:
                video_path = None

        events = []
        if video_path:
            for event_id in recording['event_ids']:
                self.event_store.update_video_path(event_id, video_path)
                updated = self.event_store.get_event(event_id)
                if updated:
                    updated.update(
                        camera_name=recording['camera_name'],
                        zone_name=recording['zone_name'],
                    )
                    events.append(updated)

        media = []
        if recording['telegram_enabled']:
            exit_event = recording['last_exit_event']
            if recording['last_exit_snapshot']:
                media.append({
                    'type': 'photo',
                    'data': recording['last_exit_snapshot'],
                    'caption': self._caption(exit_event),
                })
            if video_path:
                media.append({
                    'type': 'video',
                    'data': self.video_dir / video_path,
                    'caption': self._caption(exit_event),
                })
        return events, media

    def _close_visit(
        self,
        visit_key,
        visit,
        event_type,
    ):
        timestamp = datetime.utcnow().isoformat()
        subject_snapshot = visit.get('last_snapshot')
        payload = {
            'camera_id': visit_key[0],
            'zone_id': visit_key[1],
            'camera_name': visit['camera_name'],
            'zone_name': visit['zone_name'],
            'object_name': visit['object_name'],
            'tracking_id': visit['tracking_id'],
            'confidence': visit['confidence'],
            'event_type': event_type,
            'timestamp': timestamp,
            'snapshot_path': None,
            'video_path': None,
        }
        saved_event = self.event_store.add_event(
            payload,
            snapshot_bytes=subject_snapshot,
        )
        payload.update(saved_event)
        payload['camera_name'] = visit['camera_name']
        payload['zone_name'] = visit['zone_name']
        recording = self._zone_recordings.get((visit_key[0], visit_key[1]))
        if recording is not None:
            recording['event_ids'].append(saved_event['id'])
            recording['last_exit_snapshot'] = subject_snapshot
            recording['last_exit_event'] = payload
        self._active.pop(visit_key, None)
        return [payload], []

    @staticmethod
    def _event_payload(
        camera_id,
        zone,
        camera_name,
        detection,
        event_type,
        timestamp,
    ):
        return {
            'camera_id': camera_id,
            'zone_id': zone['id'],
            'camera_name': camera_name,
            'zone_name': zone['name'],
            'object_name': detection['object_name'],
            'tracking_id': detection['track_id'],
            'confidence': detection.get('confidence') or 0.0,
            'event_type': event_type,
            'timestamp': timestamp,
            'snapshot_path': None,
            'video_path': None,
        }

    @staticmethod
    def _caption(event):
        return (
            f"{event['object_name']} {event['event_type']} "
            f"in {event['zone_name']}\n"
            f"Camera: {event['camera_name']}\n"
            f"Time: {event['timestamp']}"
        )

    @staticmethod
    def _create_writer(path, frames_per_second, size):
        codec = cv2.VideoWriter_fourcc(*'mp4v')
        return cv2.VideoWriter(path, codec, frames_per_second, size)
