import threading
import unittest
from unittest.mock import Mock

import numpy as np

from detection.processor import DetectionProcessor


class DetectionThresholdTests(unittest.TestCase):
    def test_process_uses_the_configured_confidence_threshold(self):
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(
            predict=Mock(return_value=[Mock(names={}, boxes=[])])
        )
        processor._face_cascade = Mock(
            detectMultiScale=Mock(return_value=[])
        )
        processor._profile_face_cascade = Mock(
            detectMultiScale=Mock(return_value=[])
        )
        processor._inference_lock = threading.Lock()
        processor._read_frame = Mock(
            return_value=np.zeros((100, 100, 3), dtype=np.uint8)
        )

        processor.process(1, '0', confidence_threshold=0.6)

        self.assertEqual(
            processor.model.predict.call_args.kwargs['conf'],
            0.6,
        )


if __name__ == '__main__':
    unittest.main()
