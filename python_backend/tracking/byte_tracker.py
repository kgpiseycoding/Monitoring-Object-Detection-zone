class ByteTrackAdapter:
    def __init__(self):
        self._counter = {}

    def update(self, detections):
        result = []
        for detection in detections:
            key = detection['object_name']
            current = self._counter.get(key, 0) + 1
            self._counter[key] = current
            detection['track_id'] = current
            result.append(detection)
        return result
