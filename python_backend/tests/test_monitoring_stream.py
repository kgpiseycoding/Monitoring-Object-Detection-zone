import base64
import unittest

import cv2
import numpy as np

from main import _monitoring_frame_payload


class MonitoringStreamTests(unittest.TestCase):
    def test_preview_payload_resizes_large_frames(self):
        state = {
            'camera_name': 'Test camera',
            'detections': [],
            'zones': [],
        }

        payload = _monitoring_frame_payload(
            1,
            state,
            np.zeros((1080, 1920, 3), dtype=np.uint8),
        )

        encoded_frame = base64.b64decode(payload['frame'])
        frame = cv2.imdecode(
            np.frombuffer(encoded_frame, dtype=np.uint8),
            cv2.IMREAD_COLOR,
        )
        self.assertEqual(frame.shape[:2], (540, 960))
