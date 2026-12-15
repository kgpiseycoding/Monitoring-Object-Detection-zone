import asyncio
import base64
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from starlette.websockets import WebSocketDisconnect

from main import (
    _latest_monitoring_frame_payload,
    _monitoring_frame_payload,
    _prepare_monitoring_camera_preview,
    _update_monitoring_preview_subscription,
    connected_clients,
    monitoring_camera_state,
    monitoring_preview_clients,
    monitoring_ws,
)


class MonitoringStreamTests(unittest.TestCase):
    def test_monitoring_websocket_accepts_preview_subscription(self):
        class FakeWebSocket:
            async def accept(self):
                pass

            async def receive_text(self):
                if not hasattr(self, 'received_subscription'):
                    self.received_subscription = True
                    return '{"type":"preview_subscription","enabled":true}'
                self.assert_subscribed()
                raise WebSocketDisconnect()

            def assert_subscribed(self):
                if self not in monitoring_preview_clients:
                    raise AssertionError('Preview subscription was not applied')

        websocket = FakeWebSocket()
        try:
            asyncio.run(monitoring_ws(websocket))
            self.assertNotIn(websocket, connected_clients['monitoring'])
            self.assertNotIn(websocket, monitoring_preview_clients)
        finally:
            connected_clients['monitoring'].discard(websocket)
            monitoring_preview_clients.discard(websocket)

    def test_preview_state_is_available_before_detection_finishes(self):
        camera_id = 987654
        try:
            monitoring_camera_state.pop(camera_id, None)

            self.assertEqual(
                _prepare_monitoring_camera_preview(
                    camera_id,
                    'Test camera',
                    [],
                ),
                ('Test camera', [], []),
            )
            detections = [{'object_name': 'person'}]
            monitoring_camera_state[camera_id] = (
                'Old camera name',
                detections,
                ['old zone'],
            )
            self.assertEqual(
                _prepare_monitoring_camera_preview(
                    camera_id,
                    'Test camera',
                    ['current zone'],
                ),
                ('Test camera', detections, ['current zone']),
            )
        finally:
            monitoring_camera_state.pop(camera_id, None)

    def test_preview_subscription_controls_frame_delivery(self):
        client = object()
        try:
            _update_monitoring_preview_subscription(
                client,
                {'type': 'preview_subscription', 'enabled': False},
            )
            self.assertNotIn(client, monitoring_preview_clients)
            _update_monitoring_preview_subscription(
                client,
                {'type': 'preview_subscription', 'enabled': True},
            )
            self.assertIn(client, monitoring_preview_clients)
        finally:
            monitoring_preview_clients.discard(client)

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

    def test_preview_payload_uses_the_latest_capture_frame(self):
        latest_frame = np.full((10, 10, 3), 127, dtype=np.uint8)
        encoded_frame = {}

        def encode_jpeg(_extension, frame, _options):
            encoded_frame['frame'] = frame.copy()
            return True, np.array([1, 2, 3], dtype=np.uint8)

        with (
            patch('main.processor.latest_frame', return_value=latest_frame),
            patch('main.annotate_frame') as annotate_frame,
            patch('main.cv2.imencode', side_effect=encode_jpeg),
        ):
            payload = _latest_monitoring_frame_payload(
                1,
                'Test camera',
                [{'object_name': 'person'}],
                [],
            )

        annotate_frame.assert_called_once_with(
            latest_frame,
            [{'object_name': 'person'}],
            [],
        )
        np.testing.assert_array_equal(encoded_frame['frame'], latest_frame)
        self.assertEqual(
            base64.b64decode(payload['frame']),
            bytes([1, 2, 3]),
        )

    def test_preview_resizes_large_frames_and_scales_detection_boxes(self):
        latest_frame = np.full((720, 1280, 3), 127, dtype=np.uint8)
        detection = {
            'object_name': 'person',
            'bbox': [100, 80, 500, 600],
        }
        annotated = {}
        encoded_frame = {}

        def annotate(frame, detections, _zones):
            annotated['shape'] = frame.shape
            annotated['bbox'] = detections[0]['bbox']

        def encode_jpeg(_extension, frame, _options):
            encoded_frame['shape'] = frame.shape
            encoded_frame['options'] = _options
            return True, np.array([1, 2, 3], dtype=np.uint8)

        with (
            patch('main.processor.latest_frame', return_value=latest_frame),
            patch('main.annotate_frame', side_effect=annotate),
            patch('main.cv2.imencode', side_effect=encode_jpeg),
        ):
            payload = _latest_monitoring_frame_payload(
                1,
                'Test camera',
                [detection],
                [],
            )

        self.assertEqual(annotated['shape'], (720, 1280, 3))
        self.assertEqual(
            annotated['bbox'],
            [100.0, 80.0, 500.0, 600.0],
        )
        self.assertEqual(encoded_frame['shape'], (720, 1280, 3))
        self.assertEqual(encoded_frame['options'][-1], 92)
        self.assertEqual(payload['detections'], [detection])

    def test_preview_payload_skips_cameras_without_a_captured_frame(self):
        with patch('main.processor.latest_frame', return_value=None):
            self.assertIsNone(
                _latest_monitoring_frame_payload(1, 'Test camera', [], []),
            )
