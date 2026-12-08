import time


class ObjectTracker:
    def __init__(self, track_ttl=5.0, match_threshold=0.25):
        self.track_ttl = track_ttl
        self.match_threshold = match_threshold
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

        candidates = sorted(
            (
                (_intersection_over_union(detection['bbox'], track['bbox']),
                 track_id, detection_index)
                for track_id, track in tracks.items()
                for detection_index, detection in enumerate(detections)
                if track['object_name'] == detection['object_name']
            ),
            reverse=True,
        )
        matched_tracks = set()
        matched_detections = set()
        assignments = {}
        for overlap, track_id, detection_index in candidates:
            if overlap < self.match_threshold:
                break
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
            detection['track_id'] = track_id
            tracks[track_id] = {
                'object_name': detection['object_name'],
                'bbox': list(detection['bbox']),
                'last_seen': current_time,
            }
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
