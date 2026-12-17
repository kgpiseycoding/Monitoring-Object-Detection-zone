import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from events.visits import ZoneVisitManager
from tracking.object_tracker import ObjectTracker


class _FakeEventStore:
    def __init__(self):
        self.events = {}
        self.snapshots = {}
        self.next_id = 1

    def add_event(self, payload, snapshot_bytes=None):
        event = dict(payload)
        event.update(
            id=self.next_id,
            snapshot_path=(
                f"event_{self.next_id}.jpg" if snapshot_bytes else None
            ),
        )
        self.events[self.next_id] = event
        self.snapshots[self.next_id] = snapshot_bytes
        self.next_id += 1
        return dict(event)

    def update_video_path(self, event_id, video_path):
        self.events[event_id]['video_path'] = video_path

    def get_event(self, event_id):
        return dict(self.events[event_id])


class _FakeVideoWriter:
    def __init__(self, path):
        self.path = Path(path)
        self.frames = []

    def isOpened(self):
        return True

    def write(self, frame):
        self.frames.append(frame.copy())

    def release(self):
        self.path.write_bytes(b'mp4')


class ZoneVisitManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.event_store = _FakeEventStore()
        self.writers = []
        self.writer_frame_rates = []

        def writer_factory(path, fps, _size):
            writer = _FakeVideoWriter(path)
            self.writers.append(writer)
            self.writer_frame_rates.append(fps)
            return writer

        self.manager = ZoneVisitManager(
            event_store=self.event_store,
            video_dir=self.temp_dir.name,
            writer_factory=writer_factory,
            lost_detection_grace=5,
        )
        self.zone = {
            'id': 7,
            'name': 'Entrance',
            'enabled': True,
            'zone_type': 'rectangle',
            'coordinates': [0.2, 0.2, 0.8, 0.8],
            'selected_categories': ['person'],
            'telegram_enabled': True,
        }
        self.frame = np.zeros((40, 60, 3), dtype=np.uint8)

    def tearDown(self):
        self.temp_dir.cleanup()

    @staticmethod
    def person(track_id, center, bbox=None):
        return {
            'track_id': track_id,
            'object_name': 'person',
            'center_normalized': center,
            'bbox': bbox or [10, 10, 30, 30],
            'confidence': 0.9,
        }

    def test_logs_entry_exit_saves_clip_and_queues_photos_and_video(self):
        entries, entry_media = self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame, now=1,
        )
        self.assertEqual([event['event_type'] for event in entries], ['ENTER'])
        self.assertEqual([item['type'] for item in entry_media], ['photo'])
        entry_snapshot = cv2.imdecode(
            np.frombuffer(self.event_store.snapshots[1], dtype=np.uint8),
            cv2.IMREAD_COLOR,
        )
        self.assertLess(entry_snapshot.shape[1], self.frame.shape[1])

        first_outside, _ = self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=2,
        )
        self.assertEqual(first_outside, [])

        exits, exit_media = self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=2.6,
        )

        self.assertEqual(
            [event['event_type'] for event in exits],
            ['EXIT', 'ENTER'],
        )
        self.assertEqual([item['type'] for item in exit_media], ['photo', 'video'])
        video_path = exit_media[1]['data']
        self.assertTrue(video_path.is_file())
        self.assertEqual(self.event_store.events[1]['video_path'], video_path.name)
        self.assertEqual(self.event_store.events[2]['event_type'], 'EXIT')
        exit_snapshot = cv2.imdecode(
            np.frombuffer(self.event_store.snapshots[2], dtype=np.uint8),
            cv2.IMREAD_COLOR,
        )
        self.assertLess(exit_snapshot.shape[1], self.frame.shape[1])
        self.assertEqual(self.writers[0].frames[0].shape, self.frame.shape)

    def test_catch_all_zone_captures_cat_only_while_inside(self):
        zone = {**self.zone, 'selected_categories': []}
        cat = {
            **self.person(21, (0.9, 0.5)),
            'object_name': 'cat',
        }

        outside_events, outside_media = self.manager.process_frame(
            1, 'Front', [zone], [cat], self.frame, now=1,
        )
        self.assertEqual(outside_events, [])
        self.assertEqual(outside_media, [])

        cat['center_normalized'] = (0.5, 0.5)
        inside_events, inside_media = self.manager.process_frame(
            1, 'Front', [zone], [cat], self.frame, now=2,
        )
        self.assertEqual(
            [(event['object_name'], event['event_type']) for event in inside_events],
            [('cat', 'ENTER')],
        )
        self.assertEqual([item['type'] for item in inside_media], ['photo'])

    def test_waits_for_a_stable_class_before_starting_a_visit(self):
        detection = self.person(12, (0.5, 0.5))
        detection['_track_confirmed'] = False

        pending_events, _ = self.manager.process_frame(
            1, 'Front', [self.zone], [detection], self.frame, now=1,
        )
        self.assertEqual(pending_events, [])
        self.assertEqual(self.manager._active, {})

        detection['_track_confirmed'] = True
        confirmed_events, _ = self.manager.process_frame(
            1, 'Front', [self.zone], [detection], self.frame, now=1.2,
        )
        self.assertEqual(
            [event['event_type'] for event in confirmed_events],
            ['ENTER'],
        )

    def test_fast_moving_subject_does_not_create_duplicate_visits(self):
        tracker = ObjectTracker()
        events = []
        boxes = (
            [10, 10, 40, 60],
            [35, 10, 65, 60],
            [60, 10, 90, 60],
            [85, 10, 115, 60],
        )

        for now, bbox in enumerate(boxes):
            tracked = tracker.update(
                [self.person(0, (0.5, 0.5), bbox=bbox)],
                camera_id=1,
                now=now / 10,
            )
            frame_events, _ = self.manager.process_frame(
                1,
                'Front',
                [self.zone],
                tracked,
                self.frame,
                now=now / 10,
            )
            events.extend(frame_events)

        self.assertEqual(
            [event['event_type'] for event in events],
            ['ENTER'],
        )
        self.assertEqual(len(self.manager._active), 1)

    def test_class_flicker_does_not_hide_an_active_filtered_visit(self):
        self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame, now=1,
        )

        mislabeled = {
            **self.person(12, (0.9, 0.5)),
            'object_name': 'dog',
        }
        self.manager.process_frame(
            1, 'Front', [self.zone], [mislabeled], self.frame, now=2,
        )
        closed_events, _ = self.manager.process_frame(
            1, 'Front', [self.zone], [mislabeled], self.frame, now=2.6,
        )

        self.assertEqual(
            [event['event_type'] for event in closed_events],
            ['EXIT', 'ENTER'],
        )
        self.assertEqual(self.event_store.events[2]['event_type'], 'EXIT')
        self.assertEqual(self.event_store.events[2]['object_name'], 'person')
        self.assertEqual(self.manager._active, {})

    def test_overlapping_same_class_tracks_share_one_zone_visit(self):
        zone = {**self.zone, 'selected_categories': []}
        detections = [
            {
                **self.person(21, (0.5, 0.5), bbox=[10, 5, 50, 35]),
                'object_name': 'motorcycle',
            },
            {
                **self.person(22, (0.5, 0.5), bbox=[12, 7, 48, 33]),
                'object_name': 'motorcycle',
            },
        ]

        first_events, _ = self.manager.process_frame(
            1, 'Front', [zone], detections, self.frame, now=1,
        )
        next_events, _ = self.manager.process_frame(
            1,
            'Front',
            [zone],
            [
                {
                    **self.person(23, (0.5, 0.5), bbox=[11, 6, 49, 34]),
                    'object_name': 'motorcycle',
                },
            ],
            self.frame,
            now=1.2,
        )

        self.assertEqual(
            [event['event_type'] for event in first_events],
            ['ENTER'],
        )
        self.assertEqual(next_events, [])
        self.assertEqual(len(self.manager._active), 1)

    def test_distant_same_class_tracks_remain_separate_visits(self):
        zone = {**self.zone, 'selected_categories': []}
        events, _ = self.manager.process_frame(
            1,
            'Front',
            [zone],
            [
                {
                    **self.person(21, (0.3, 0.3), bbox=[10, 5, 20, 15]),
                    'object_name': 'motorcycle',
                },
                {
                    **self.person(22, (0.7, 0.7), bbox=[40, 20, 50, 30]),
                    'object_name': 'motorcycle',
                },
            ],
            self.frame,
            now=1,
        )

        self.assertEqual(
            [event['event_type'] for event in events],
            ['ENTER', 'ENTER'],
        )
        self.assertEqual(len(self.manager._active), 2)

    def test_brief_boundary_jitter_does_not_close_a_visit(self):
        self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame, now=1,
        )

        outside_events, _ = self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=2,
        )
        returned_events, _ = self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame, now=2.2,
        )
        self.assertEqual(outside_events, [])
        self.assertEqual(returned_events, [])

        self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=3,
        )
        exits, _ = self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=3.6,
        )
        self.assertIn('EXIT', [event['event_type'] for event in exits])

    def test_waits_five_seconds_before_exiting_a_temporarily_missing_track(self):
        self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame, now=1,
        )

        during_grace, _ = self.manager.process_frame(
            1, 'Front', [self.zone], [], self.frame, now=5.9,
        )
        after_grace, _ = self.manager.process_frame(
            1, 'Front', [self.zone], [], self.frame, now=6,
        )

        self.assertEqual(during_grace, [])
        self.assertEqual(
            [event['event_type'] for event in after_grace],
            ['EXIT', 'ENTER'],
        )

    def test_camera_frame_gap_does_not_create_a_false_exit(self):
        self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame,
            now=1,
        )

        during_gap, _ = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [],
            None,
            now=20,
        )
        after_reconnect, _ = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [],
            self.frame,
            now=20.1,
        )
        after_detection_grace, _ = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [],
            self.frame,
            now=25.1,
        )

        self.assertEqual(during_gap, [])
        self.assertEqual(after_reconnect, [])
        self.assertEqual(
            [event['event_type'] for event in after_detection_grace],
            ['EXIT', 'ENTER'],
        )

    def test_missing_track_exit_uses_last_snapshot_of_the_subject(self):
        subject_frame = self.frame.copy()
        subject_frame[10:30, 10:30] = [0, 0, 255]
        self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(12, (0.5, 0.5))],
            subject_frame,
            now=1,
            snapshot_frame=subject_frame,
        )
        entry_snapshot = self.event_store.snapshots[1]

        background_frame = self.frame.copy()
        background_frame[10:30, 10:30] = [255, 0, 0]
        events, _ = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [],
            background_frame,
            now=6,
            snapshot_frame=background_frame,
        )

        exit_event = next(
            event for event in events if event['event_type'] == 'EXIT'
        )
        self.assertEqual(
            self.event_store.snapshots[exit_event['id']],
            entry_snapshot,
        )

    def test_outside_zone_exit_uses_last_snapshot_from_inside_the_zone(self):
        subject_frame = self.frame.copy()
        subject_frame[10:30, 10:30] = [0, 0, 255]
        self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(12, (0.5, 0.5))],
            subject_frame,
            now=1,
            snapshot_frame=subject_frame,
        )
        entry_snapshot = self.event_store.snapshots[1]

        outside_frame = self.frame.copy()
        outside_frame[10:30, 48:58] = [255, 0, 0]
        before_exit, _ = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [
                self.person(
                    12,
                    (0.9, 0.5),
                    bbox=[48, 10, 58, 30],
                ),
            ],
            outside_frame,
            now=2,
            snapshot_frame=outside_frame,
        )
        self.assertFalse(any(
            event['event_type'] == 'EXIT'
            for event in before_exit
        ))

        events, _ = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [
                self.person(
                    12,
                    (0.9, 0.5),
                    bbox=[48, 10, 58, 30],
                ),
            ],
            outside_frame,
            now=2.6,
            snapshot_frame=outside_frame,
        )

        exit_event = next(
            event for event in events if event['event_type'] == 'EXIT'
        )
        self.assertEqual(
            self.event_store.snapshots[exit_event['id']],
            entry_snapshot,
        )

    def test_returning_inside_resets_the_outside_exit_grace(self):
        self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame, now=1,
        )
        self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=2,
        )
        self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame, now=2.3,
        )
        self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=2.4,
        )

        before_grace, _ = self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=2.8,
        )
        after_grace, _ = self.manager.process_frame(
            1, 'Front', [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame, now=3,
        )

        self.assertEqual(before_grace, [])
        self.assertIn(
            'EXIT',
            [event['event_type'] for event in after_grace],
        )

    def test_records_camera_frames_until_the_subject_leaves_the_zone(self):
        self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame,
            now=1,
            frames_per_second=20,
        )

        for _ in range(20):
            self.manager.record_camera_frame(1, self.frame)
        self.manager.record_camera_frame(2, self.frame)
        self.assertEqual(len(self.writers[0].frames), 21)
        self.assertEqual(self.writer_frame_rates, [20])

        self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame,
            now=2,
            frames_per_second=20,
        )
        self.manager.record_camera_frame(1, self.frame)

        self.assertEqual(len(self.writers[0].frames), 22)
        self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(12, (0.9, 0.5))],
            self.frame,
            now=2.6,
            frames_per_second=20,
        )
        self.manager.record_camera_frame(1, self.frame)

        self.assertEqual(len(self.writers[0].frames), 22)

    def test_recorded_frames_highlight_only_subjects_inside_the_zone(self):
        frame = self.frame.copy()
        frame[35, 50] = [0, 0, 255]
        self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [
                self.person(12, (0.5, 0.5), bbox=[5, 5, 20, 20]),
                {
                    **self.person(13, (0.5, 0.5), bbox=[25, 5, 40, 20]),
                    'object_name': 'dog',
                },
            ],
            frame,
            now=1,
        )

        self.manager.record_camera_frame(1, frame)
        recorded_frame = self.writers[0].frames[-1]

        self.assertTrue(np.any(recorded_frame[:, :, 1] > 180))
        np.testing.assert_array_equal(recorded_frame[35, 50], [0, 0, 255])
        np.testing.assert_array_equal(recorded_frame[25, 25], [0, 0, 0])
        self.assertEqual(recorded_frame.shape, self.frame.shape)
        self.assertFalse(np.any(self.frame))

    def test_subject_snapshot_uses_clean_frame_without_detection_overlay(self):
        snapshot_frame = self.frame.copy()
        snapshot_frame[12:28, 12:28] = [0, 0, 255]
        annotated_frame = snapshot_frame.copy()
        cv2.rectangle(annotated_frame, (10, 10), (30, 30), (74, 222, 128), 2)

        self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(12, (0.5, 0.5))],
            annotated_frame,
            now=1,
            snapshot_frame=snapshot_frame,
        )

        snapshot = cv2.imdecode(
            np.frombuffer(self.event_store.snapshots[1], dtype=np.uint8),
            cv2.IMREAD_COLOR,
        )
        self.assertTrue(np.any(snapshot[:, :, 2] > 200))
        self.assertFalse(np.any(snapshot[:, :, 1] > 180))

    def test_face_event_snapshot_captures_the_matching_person(self):
        self.zone['selected_categories'] = ['face']
        person = self.person(11, (0.5, 0.5), bbox=[10, 5, 50, 38])
        face = self.person(12, (0.5, 0.325), bbox=[25, 8, 35, 18])
        face.update(object_name='face', confidence=None)

        events, _ = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [person, face],
            self.frame,
            now=1,
        )

        self.assertEqual([event['object_name'] for event in events], ['face'])
        snapshot = cv2.imdecode(
            np.frombuffer(self.event_store.snapshots[1], dtype=np.uint8),
            cv2.IMREAD_COLOR,
        )
        self.assertGreater(snapshot.shape[1], 35)

    def test_shares_one_clip_and_telegram_media_across_zone_activity(self):
        first_entry, first_entry_media = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(12, (0.5, 0.5))],
            self.frame,
            now=1,
        )
        self.manager.record_camera_frame(1, self.frame)

        second_entry, second_entry_media = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [
                self.person(12, (0.5, 0.5)),
                self.person(13, (0.6, 0.6), bbox=[32, 12, 52, 32]),
            ],
            self.frame,
            now=2,
        )
        self.assertEqual([event['event_type'] for event in first_entry], ['ENTER'])
        self.assertEqual([event['event_type'] for event in second_entry], ['ENTER'])
        self.assertEqual([item['type'] for item in first_entry_media], ['photo'])
        self.assertEqual(second_entry_media, [])
        self.assertEqual(len(self.writers), 1)

        first_exit, first_exit_media = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [
                self.person(12, (0.9, 0.5)),
                self.person(13, (0.6, 0.6), bbox=[32, 12, 52, 32]),
            ],
            self.frame,
            now=3,
        )
        self.assertEqual(first_exit, [])
        self.assertEqual(first_exit_media, [])

        interim_events, interim_media = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [
                self.person(12, (0.9, 0.5)),
                self.person(13, (0.9, 0.5), bbox=[32, 12, 52, 32]),
            ],
            self.frame,
            now=4,
        )
        self.assertEqual(
            [event['event_type'] for event in interim_events],
            ['EXIT'],
        )
        self.assertEqual(interim_media, [])

        final_events, final_media = self.manager.process_frame(
            1,
            'Front',
            [self.zone],
            [self.person(13, (0.9, 0.5), bbox=[32, 12, 52, 32])],
            self.frame,
            now=4.6,
        )

        self.assertEqual(
            {event['video_path'] for event in self.event_store.events.values()},
            {'zone_1.mp4'},
        )
        self.assertEqual(len(self.writers), 1)
        self.assertEqual(
            [item['type'] for item in final_media],
            ['photo', 'video'],
        )
        self.assertEqual(
            {event['id'] for event in final_events},
            {1, 2, 3, 4},
        )


if __name__ == '__main__':
    unittest.main()
