import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from detection.processor import DetectionProcessor, _model_path


class DetectionProcessorTests(unittest.TestCase):
    def test_model_path_resolves_from_backend_source(self):
        expected = Path(__file__).resolve().parents[1] / 'yolo11n.pt'

        self.assertEqual(_model_path(), str(expected))

    def test_model_path_resolves_from_frozen_bundle(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            model_path = Path(temp_dir) / 'python_backend' / 'yolo11n.pt'
            model_path.parent.mkdir()
            model_path.touch()
            with (
                patch.object(sys, 'frozen', True, create=True),
                patch.object(sys, '_MEIPASS', temp_dir, create=True),
            ):
                self.assertEqual(_model_path(), str(model_path))

    def test_missing_model_has_an_explicit_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(sys, 'frozen', True, create=True),
                patch.object(sys, '_MEIPASS', temp_dir, create=True),
            ):
                with self.assertRaisesRegex(FileNotFoundError, 'yolo11n.pt'):
                    _model_path()

    @patch('detection.processor.cv2.CascadeClassifier')
    @patch('detection.processor._select_inference_device', return_value='cpu')
    @patch('detection.processor._load_yolo')
    def test_loads_model_lazily(
        self,
        load_yolo,
        select_device,
        cascade_classifier,
    ):
        model = Mock()
        load_yolo.return_value = model
        cascade_classifier.return_value.empty.return_value = False

        processor = DetectionProcessor()
        load_yolo.assert_not_called()

        processor._ensure_model()

        load_yolo.assert_called_once_with(_model_path())
        select_device.assert_called_once_with()
        self.assertIs(processor.model, model)
        self.assertEqual(processor._device, 'cpu')

    @patch('detection.processor.os.cpu_count', return_value=12)
    @patch.dict('sys.modules')
    def test_caps_torch_threads_for_cpu_inference(self, _cpu_count):
        torch = Mock()
        torch.cuda.is_available.return_value = False
        torch.backends.mps.is_available.return_value = False
        with patch.dict('sys.modules', {'torch': torch}):
            from detection.processor import _select_inference_device

            device = _select_inference_device()

        self.assertEqual(device, 'cpu')
        torch.set_num_threads.assert_called_once_with(4)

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
        processor._profile_face_cascade = Mock(
            detectMultiScale=Mock(return_value=[])
        )
        processor._inference_lock = threading.Lock()
        processor._processed_raw_frames = {}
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
        self.assertEqual(crop.shape[:2], (32, 32))
        self.assertNotIn('classes', processor.model.predict.call_args.kwargs)
        self.assertEqual(processor.model.predict.call_args.kwargs['conf'], 0.25)
        self.assertEqual(processor.model.predict.call_args.kwargs['imgsz'], 512)
        self.assertIn('device', processor.model.predict.call_args.kwargs)
        self.assertIsNotNone(frame)
        np.testing.assert_array_equal(
            processor.raw_frame_for_last_detection(1),
            np.zeros((100, 100, 3), dtype=np.uint8),
        )

    def test_can_skip_preview_jpeg_encoding(self):
        result = Mock(names={}, boxes=[])
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(predict=Mock(return_value=[result]))
        processor._inference_lock = threading.Lock()
        processor._read_frame = Mock(
            return_value=np.zeros((100, 100, 3), dtype=np.uint8)
        )

        with patch('detection.processor.cv2.imencode') as encode:
            detections, frame = processor.process(
                1,
                '0',
                encode_frame=False,
            )

        self.assertEqual(detections, [])
        self.assertIsNone(frame)
        encode.assert_not_called()

    def test_marks_alerts_only_for_selected_objects_inside_enabled_zone(self):
        boxes = [
            Mock(
                xyxy=[np.array(bbox)],
                cls=[np.array(class_id)],
                conf=[np.array(0.9)],
            )
            for class_id, bbox in (
                (0, [10, 10, 30, 30]),
                (16, [10, 10, 30, 30]),
                (0, [70, 70, 90, 90]),
            )
        ]
        result = Mock(names={0: 'person', 16: 'dog'}, boxes=boxes)
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(predict=Mock(return_value=[result]))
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

        detections, _ = processor.process(
            1,
            '0',
            [
                {
                    'zone_type': 'rectangle',
                    'coordinates': [0.1, 0.1, 0.4, 0.4],
                    'enabled': True,
                    'alert_enabled': True,
                    'selected_categories': ['person'],
                }
            ],
        )

        self.assertEqual(
            [item['in_alert_zone'] for item in detections],
            [True, False, False],
        )

    def test_person_zone_membership_uses_the_feet_point(self):
        person = Mock(
            xyxy=[np.array([45, 20, 55, 60])],
            cls=[np.array(0)],
            conf=[np.array(0.9)],
        )
        result = Mock(names={0: 'person'}, boxes=[person])
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(predict=Mock(return_value=[result]))
        processor._inference_lock = threading.Lock()
        processor._read_frame = Mock(
            return_value=np.zeros((100, 100, 3), dtype=np.uint8)
        )
        zone_a = {
            'zone_type': 'rectangle',
            'coordinates': [0.3, 0.2, 0.7, 0.45],
            'enabled': True,
            'alert_enabled': True,
            'selected_categories': ['person'],
        }
        zone_door = {
            **zone_a,
            'coordinates': [0.3, 0.5, 0.7, 0.8],
        }

        zone_a_detections, _ = processor.process(1, '0', [zone_a])
        door_detections, _ = processor.process(1, '0', [zone_door])

        self.assertEqual(
            zone_a_detections[0]['center_normalized'],
            [0.5, 0.6],
        )
        self.assertFalse(zone_a_detections[0]['in_alert_zone'])
        self.assertTrue(door_detections[0]['in_alert_zone'])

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
        processor._profile_face_cascade = Mock(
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
        person = Mock(
            xyxy=[np.array([10, 0, 70, 80])],
            cls=[np.array(0)],
            conf=[np.array(0.9)],
        )
        result = Mock(names={0: 'person'}, boxes=[person])
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(predict=Mock(return_value=[result]))
        processor._face_cascade = Mock(
            detectMultiScale=Mock(return_value=np.array([[20, 10, 40, 40]]))
        )
        processor._profile_face_cascade = Mock(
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
                    'telegram_enabled': True,
                    'selected_categories': ['face'],
                }
            ],
        )

        self.assertEqual(
            [item['object_name'] for item in detections],
            ['person', 'face'],
        )
        self.assertIsNone(detections[1]['confidence'])
        self.assertEqual(detections[1]['center_normalized'], [0.4, 0.8])
        crop = cv2.imdecode(
            np.frombuffer(detections[1]['_snapshot_jpeg'], dtype=np.uint8),
            cv2.IMREAD_COLOR,
        )
        self.assertEqual(crop.shape[:2], (64, 68))
        processor._face_cascade.detectMultiScale.assert_called_once()
        self.assertEqual(
            processor._profile_face_cascade.detectMultiScale.call_count,
            2,
        )

    def test_scales_face_detection_for_large_frames_and_maps_boxes_back(self):
        processor = DetectionProcessor.__new__(DetectionProcessor)
        person = Mock(
            xyxy=[np.array([0, 0, 100, 100])],
            cls=[np.array(0)],
            conf=[np.array(0.9)],
        )
        processor.model = Mock(
            predict=Mock(
                return_value=[Mock(names={0: 'person'}, boxes=[person])]
            )
        )
        processor._face_cascade = Mock(
            detectMultiScale=Mock(return_value=np.array([[15, 8, 30, 30]]))
        )
        processor._profile_face_cascade = Mock(
            detectMultiScale=Mock(return_value=[])
        )
        processor._inference_lock = threading.Lock()
        processor._read_frame = Mock(
            return_value=np.zeros((720, 1280, 3), dtype=np.uint8)
        )

        detections, _ = processor.process(
            1,
            '0',
            [
                {
                    'zone_type': 'rectangle',
                    'coordinates': [0, 0, 1, 1],
                    'enabled': True,
                    'selected_categories': ['face'],
                }
            ],
        )

        face = next(
            item for item in detections if item['object_name'] == 'face'
        )
        self.assertEqual(face['bbox'], [20.0, 11.0, 60.0, 51.0])
        face_detection_frame = (
            processor._face_cascade.detectMultiScale.call_args.args[0]
        )
        self.assertEqual(face_detection_frame.shape, (540, 960))
        self.assertEqual(
            processor._face_cascade.detectMultiScale.call_args.kwargs['minSize'],
            (24, 24),
        )

    def test_rejects_face_detection_without_matching_person(self):
        person = Mock(
            xyxy=[np.array([0, 0, 15, 20])],
            cls=[np.array(0)],
            conf=[np.array(0.9)],
        )
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(
            predict=Mock(
                return_value=[Mock(names={0: 'person'}, boxes=[person])]
            )
        )
        processor._face_cascade = Mock(
            detectMultiScale=Mock(return_value=np.array([[20, 10, 40, 40]]))
        )
        processor._profile_face_cascade = Mock(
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
                    'telegram_enabled': True,
                    'selected_categories': ['face'],
                }
            ],
        )

        self.assertEqual(
            [item['object_name'] for item in detections],
            ['person'],
        )

    def test_detects_faces_profiled_in_either_direction(self):
        people = [
            Mock(
                xyxy=[np.array(bbox)],
                cls=[np.array(0)],
                conf=[np.array(0.9)],
            )
            for bbox in ([5, 5, 35, 40], [25, 5, 55, 40])
        ]
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(
            predict=Mock(
                return_value=[Mock(names={0: 'person'}, boxes=people)]
            )
        )
        processor._face_cascade = Mock(
            detectMultiScale=Mock(return_value=[])
        )
        processor._profile_face_cascade = Mock(
            detectMultiScale=Mock(
                side_effect=[
                    np.array([[10, 10, 20, 20]]),
                    np.array([[50, 10, 20, 20]]),
                ]
            )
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
                    'coordinates': [0, 0, 1, 1],
                    'enabled': True,
                    'selected_categories': ['face'],
                }
            ],
        )

        self.assertEqual(
            [
                item['bbox']
                for item in detections
                if item['object_name'] == 'face'
            ],
            [[10.0, 10.0, 30.0, 30.0], [30.0, 10.0, 50.0, 30.0]],
        )

    def test_skips_face_detection_if_zone_does_not_select_faces(self):
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor.model = Mock(
            predict=Mock(return_value=[Mock(names={}, boxes=[])])
        )
        processor._face_cascade = Mock()
        processor._profile_face_cascade = Mock()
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
        processor._profile_face_cascade.detectMultiScale.assert_not_called()

    def test_opens_rtsp_stream_over_tcp_with_timeouts(self):
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor._captures = {}
        processor._capture_lock = threading.Lock()
        capture = Mock()
        capture.isOpened.return_value = True
        stop_reading = threading.Event()
        captured_frame = np.zeros((10, 10, 3), dtype=np.uint8)

        def read_frame():
            if stop_reading.wait(0.01):
                return False, None
            return True, captured_frame

        capture.read.side_effect = read_frame
        capture.release.side_effect = stop_reading.set

        with patch.dict(os.environ, {}, clear=True):
            with patch(
                'detection.processor.cv2.VideoCapture',
                return_value=capture,
            ) as video_capture:
                frame = processor._read_frame(1, 'rtsp://camera.local/live')
            self.assertEqual(
                os.environ.get('OPENCV_FFMPEG_CAPTURE_OPTIONS'),
                'rtsp_transport;tcp',
            )

        self.assertIsNotNone(frame)
        self.assertEqual(
            video_capture.call_args.args,
            (
                'rtsp://camera.local/live',
                cv2.CAP_FFMPEG,
                [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                    5000,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                    5000,
                ],
            ),
        )
        processor.release(1)

    @patch('detection.processor.sys.platform', 'win32')
    def test_opens_usb_camera_with_windows_directshow_backend(self):
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor._captures = {}
        processor._capture_lock = threading.Lock()
        capture = Mock()
        capture.isOpened.return_value = True
        stop_reading = threading.Event()
        captured_frame = np.zeros((10, 10, 3), dtype=np.uint8)

        def read_frame():
            if stop_reading.wait(0.01):
                return False, None
            return True, captured_frame

        capture.read.side_effect = read_frame
        capture.release.side_effect = stop_reading.set

        with patch(
            'detection.processor.cv2.VideoCapture',
            return_value=capture,
        ) as video_capture:
            frame = processor._read_frame(1, '0')

        self.assertIsNotNone(frame)
        self.assertEqual(
            video_capture.call_args.args,
            (0, cv2.CAP_DSHOW),
        )
        processor.release(1)

    def test_reads_latest_frame_from_continuous_capture(self):
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor._captures = {}
        processor._capture_lock = threading.Lock()
        processor._frame_callback = None
        first_frame = np.zeros((10, 10, 3), dtype=np.uint8)
        latest_frame = np.ones((10, 10, 3), dtype=np.uint8)
        latest_frame_read = threading.Event()
        captured_frames = []
        two_frames_recorded = threading.Event()
        stop_reading = threading.Event()
        read_count = 0
        capture = Mock()
        capture.isOpened.return_value = True

        def record_frame(camera_id, frame):
            captured_frames.append((camera_id, frame.copy()))
            if len(captured_frames) == 2:
                two_frames_recorded.set()

        processor.set_frame_callback(record_frame)

        def read_frame():
            nonlocal read_count
            read_count += 1
            if read_count == 1:
                return True, first_frame
            if read_count == 2:
                latest_frame_read.set()
                return True, latest_frame
            stop_reading.wait()
            return False, None

        capture.read.side_effect = read_frame
        capture.release.side_effect = stop_reading.set

        with patch(
            'detection.processor.cv2.VideoCapture',
            return_value=capture,
        ):
            initial_frame = processor._read_frame(1, 'rtsp://camera.local/live')
            self.assertTrue(latest_frame_read.wait(timeout=1))
            frame = processor._read_frame(1, 'rtsp://camera.local/live')

        self.assertIsNotNone(initial_frame)
        np.testing.assert_array_equal(frame, latest_frame)
        self.assertTrue(two_frames_recorded.wait(timeout=1))
        self.assertEqual([camera_id for camera_id, _ in captured_frames], [1, 1])
        np.testing.assert_array_equal(captured_frames[0][1], first_frame)
        np.testing.assert_array_equal(captured_frames[1][1], latest_frame)
        processor.release(1)

    def test_latest_frame_returns_a_copy_of_the_current_capture_frame(self):
        processor = DetectionProcessor.__new__(DetectionProcessor)
        processor._capture_lock = threading.Lock()
        captured_frame = np.ones((10, 10, 3), dtype=np.uint8)
        processor._captures = {
            1: Mock(latest_frame=captured_frame),
        }

        frame = processor.latest_frame(1)

        np.testing.assert_array_equal(frame, captured_frame)
        self.assertIsNot(frame, captured_frame)
        self.assertIsNone(processor.latest_frame(2))


if __name__ == '__main__':
    unittest.main()
