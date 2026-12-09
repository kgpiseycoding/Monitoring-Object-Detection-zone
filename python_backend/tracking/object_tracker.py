from collections import Counter
import time

_CLASS_HISTORY_SIZE = 5
_MIN_CLASS_VOTES = 3
_CROSS_CLASS_MATCH_THRESHOLD = 0.55


class ObjectTracker:
    def __init__(self, track_ttl=5.0, match_threshold=0.25):
        self.track_ttl = track_ttl
        self.match_threshold = match_threshold
        self.cross_class_match_threshold = _CROSS_CLASS_MATCH_THRESHOLD
        self._tracks = {}
        self._counter = 0

    def update(self, detections, camera_id=0, now=None):
        current_time = time.monotonic() if now is None else now
        tracks = self._tracks.setdefault(camera_id, {})
        tracks = {
            track_id: track
            for track_id, track in tracks.items()
            if current_time - track['last_seen'] <= self.track_ttl
        }
        self._tracks[camera_id] = tracks

        candidates = []
        for track_id, track in tracks.items():
            for detection_index, detection in enumerate(detections):
                same_class = track['object_name'] == detection['object_name']
                overlap = _intersection_over_union(
                    detection['bbox'],
                    track['bbox'],
                )
                threshold = (
                    self.match_threshold
                    if same_class
                    else self.cross_class_match_threshold
                )
                if overlap >= threshold:
                    candidates.append(
                        (
                            0 if same_class else 1,
                            -overlap,
                            track_id,
                            detection_index,
                        ),
                    )
        candidates.sort()

        matched_tracks = set()
        matched_detections = set()
        assignments = {}
        for (
            _class_priority,
            _negative_overlap,
            track_id,
            detection_index,
        ) in candidates:
            if track_id in matched_tracks or detection_index in matched_detections:
                continue
            matched_tracks.add(track_id)
            matched_detections.add(detection_index)
            assignments[detection_index] = track_id

        for detection_index, detection in enumerate(detections):
            track_id = assignments.get(detection_index)
            if track_id is None:
                self._counter += 1
                track_id = self._counter
                tracks[track_id] = {
                    'object_name': detection['object_name'],
                    'class_history': [
                        (detection['object_name'], detection.get('confidence')),
                    ],
                    'class_confirmed': False,
                    'confidence': detection.get('confidence'),
                    'bbox': list(detection['bbox']),
                    'last_seen': current_time,
                }
            else:
                track = tracks[track_id]
                class_history = track['class_history']
                class_history.append(
                    (detection['object_name'], detection.get('confidence')),
                )
                if len(class_history) > _CLASS_HISTORY_SIZE:
                    del class_history[:-_CLASS_HISTORY_SIZE]

                votes = Counter(name for name, _confidence in class_history)
                most_votes = max(votes.values())
                strongest_class = next(
                    (
                        name
                        for name, _confidence in reversed(class_history)
                        if votes[name] == most_votes
                    ),
                    None,
                )
                if votes.get(track['object_name']) == most_votes:
                    strongest_class = track['object_name']
                if most_votes >= _MIN_CLASS_VOTES:
                    if strongest_class != track['object_name']:
                        track['object_name'] = strongest_class
                        track['confidence'] = next(
                            confidence
                            for name, confidence in reversed(class_history)
                            if name == strongest_class
                        )
                    elif detection['object_name'] == track['object_name']:
                        track['confidence'] = detection.get('confidence')
                    track['class_confirmed'] = True
                elif detection['object_name'] == track['object_name']:
                    track['confidence'] = detection.get('confidence')

                detection['object_name'] = track['object_name']
                detection['confidence'] = track['confidence']
                track['bbox'] = list(detection['bbox'])
                track['last_seen'] = current_time

            detection['track_id'] = track_id
            detection['_track_confirmed'] = tracks[track_id]['class_confirmed']
        return detections

    def reset_camera(self, camera_id):
        self._tracks.pop(camera_id, None)


def _intersection_over_union(first, second):
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    if intersection == 0:
        return 0.0
    first_area = max(0.0, first[2] - first[0]) * max(
        0.0,
        first[3] - first[1],
    )
    second_area = max(0.0, second[2] - second[0]) * max(
        0.0,
        second[3] - second[1],
    )
    union = first_area + second_area - intersection
    return intersection / union if union else 0.0
