import base64
import unittest

from main import _monitoring_frame_payload


class MonitoringStreamTests(unittest.TestCase):
    def test_preview_payload_reuses_the_detection_jpeg(self):
        detection_jpeg = b'detection-frame'
        detections = [
            {'object_name': 'person', '_snapshot_jpeg': b'private'},
        ]

        payload = _monitoring_frame_payload(
            1,
            'Test camera',
            detections,
            detection_jpeg,
        )

        self.assertEqual(payload['type'], 'frame')
        self.assertEqual(payload['camera_name'], 'Test camera')
        self.assertEqual(payload['detections'], [{'object_name': 'person'}])
        self.assertEqual(
            base64.b64decode(payload['frame']),
            detection_jpeg,
        )
