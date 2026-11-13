import threading
import unittest
from unittest.mock import Mock

import cv2
import numpy as np

from detection.processor import DetectionProcessor


class DetectionProcessorTests(unittest.TestCase):
    def test_keeps_detections_from_all_model_classes(self):
        boxes = [
            Mock(
                xyxy=[np.array([10, 10, 30, 30])],
                cls=[np.array(class_id)],
                conf=[np.array(0.9)],
            )
            for class_id in (0, 16)
        ]
        result = Mock(names={0: 'person', 16: 'dog'}, boxes=boxes)
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(predict=Mock(return_value=[result]))
        processor._face_cascade = Mock(
            detectMultiScale=Mock(return_value=[])
        )
        processor._inference_lock = threading.Lock()
        processor._read_frame = Mock(
            return_value=np.zeros((100, 100, 3), dtype=np.uint8)
        )

        detections, frame = processor.process(
            1,
            '0',
            [
                {
                    'name': 'Test zone',
                    'zone_type': 'rectangle',
                    'coordinates': [0.1, 0.1, 0.9, 0.9],
                    'enabled': True,
                    'telegram_enabled': True,
                    'selected_categories': [],
                }
            ],
        )

        self.assertEqual(
            [detection['object_name'] for detection in detections],
            ['person', 'dog'],
        )
        crop = cv2.imdecode(
            np.frombuffer(detections[0]['_snapshot_jpeg'], dtype=np.uint8),
            cv2.IMREAD_COLOR,
        )
        self.assertEqual(crop.shape[:2], (20, 20))
        self.assertNotIn('classes', processor.model.predict.call_args.kwargs)
        self.assertIsNotNone(frame)

    def test_only_captures_crop_for_telegram_enabled_matching_zone(self):
        boxes = [
            Mock(
                xyxy=[np.array([10, 10, 30, 30])],
                cls=[np.array(16)],
                conf=[np.array(0.9)],
            )
        ]
        result = Mock(names={16: 'dog'}, boxes=boxes)
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(predict=Mock(return_value=[result]))
        processor._face_cascade = Mock(
            detectMultiScale=Mock(return_value=[])
        )
        processor._inference_lock = threading.Lock()
        processor._read_frame = Mock(
            return_value=np.zeros((100, 100, 3), dtype=np.uint8)
        )

        detections, _ = processor.process(
            1,
            '0',
            [
                {
                    'zone_type': 'rectangle',
                    'coordinates': [0.1, 0.1, 0.9, 0.9],
                    'enabled': True,
                    'telegram_enabled': False,
                    'selected_categories': [],
                }
            ],
        )

        self.assertNotIn('_snapshot_jpeg', detections[0])

    def test_detects_and_crops_face_for_matching_telegram_zone(self):
        result = Mock(names={}, boxes=[])
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(predict=Mock(return_value=[result]))
        processor._face_cascade = Mock(
            detectMultiScale=Mock(return_value=np.array([[30, 20, 20, 20]]))
        )
        processor._inference_lock = threading.Lock()
        processor._read_frame = Mock(
            return_value=np.zeros((100, 100, 3), dtype=np.uint8)
        )

        detections, _ = processor.process(
            1,
            '0',
            [
                {
                    'zone_type': 'rectangle',
                    'coordinates': [0.1, 0.1, 0.9, 0.9],
                    'enabled': True,
                    'telegram_enabled': True,
                    'selected_categories': ['face'],
                }
            ],
        )

        self.assertEqual([item['object_name'] for item in detections], ['face'])
        self.assertIsNone(detections[0]['confidence'])
        crop = cv2.imdecode(
            np.frombuffer(detections[0]['_snapshot_jpeg'], dtype=np.uint8),
            cv2.IMREAD_COLOR,
        )
        self.assertEqual(crop.shape[:2], (28, 28))
        processor._face_cascade.detectMultiScale.assert_called_once()

    def test_skips_face_detection_if_zone_does_not_select_faces(self):
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(
            predict=Mock(return_value=[Mock(names={}, boxes=[])])
        )
        processor._face_cascade = Mock()
        processor._inference_lock = threading.Lock()
        processor._read_frame = Mock(
            return_value=np.zeros((100, 100, 3), dtype=np.uint8)
        )

        processor.process(
            1,
            '0',
            [
                {
                    'zone_type': 'rectangle',
                    'coordinates': [0.1, 0.1, 0.9, 0.9],
                    'enabled': True,
                    'telegram_enabled': True,
                    'selected_categories': ['person'],
                }
            ],
        )

        processor._face_cascade.detectMultiScale.assert_not_called()


if __name__ == '__main__':
    unittest.main()
