import unittest

from tracking.object_tracker import ObjectTracker


class ObjectTrackerTests(unittest.TestCase):
    @staticmethod
    def detection(bbox, object_name='person'):
        return {'object_name': object_name, 'bbox': bbox}

    def test_keeps_ids_across_frames_and_cameras_separate(self):
        tracker = ObjectTracker()
        first = tracker.update(
            [self.detection([10, 10, 40, 60])],
            camera_id=1,
            now=0,
        )[0]['track_id']
        same = tracker.update(
            [self.detection([12, 12, 42, 62])],
            camera_id=1,
            now=1,
        )[0]['track_id']
        other_camera = tracker.update(
            [self.detection([12, 12, 42, 62])],
            camera_id=2,
            now=1,
        )[0]['track_id']

        self.assertEqual(first, same)
        self.assertNotEqual(first, other_camera)

    def test_retains_track_for_grace_period_then_assigns_new_id(self):
        tracker = ObjectTracker(track_ttl=5.0)
        original = tracker.update(
            [self.detection([10, 10, 40, 60])],
            now=0,
        )[0]['track_id']
        within_grace = tracker.update(
            [self.detection([10, 10, 40, 60])],
            now=4.9,
        )[0]['track_id']
        after_grace = tracker.update(
            [self.detection([10, 10, 40, 60])],
            now=10,
        )[0]['track_id']

        self.assertEqual(original, within_grace)
        self.assertNotEqual(original, after_grace)

    def test_keeps_id_when_a_subject_moves_faster_than_box_overlap(self):
        tracker = ObjectTracker()
        first = tracker.update(
            [self.detection([10, 10, 40, 60])],
            camera_id=1,
            now=0,
        )[0]['track_id']
        second = tracker.update(
            [self.detection([35, 10, 65, 60])],
            camera_id=1,
            now=0.1,
        )[0]['track_id']
        third = tracker.update(
            [self.detection([60, 10, 90, 60])],
            camera_id=1,
            now=0.2,
        )[0]['track_id']

        self.assertEqual(first, second)
        self.assertEqual(second, third)

    def test_stabilizes_transient_class_changes_on_the_same_track(self):
        tracker = ObjectTracker()
        tracked = []

        for now, object_name in enumerate(
            ('car', 'dog', 'car', 'dog', 'car'),
        ):
            detection = self.detection(
                [10, 10, 40, 60],
                object_name=object_name,
            )
            tracked.extend(
                tracker.update([detection], camera_id=1, now=now),
            )

        self.assertEqual(
            {detection['track_id'] for detection in tracked},
            {tracked[0]['track_id']},
        )
        self.assertEqual(
            [detection['object_name'] for detection in tracked],
            ['car'] * len(tracked),
        )
        self.assertTrue(tracked[-1]['_track_confirmed'])

    def test_corrects_an_initial_class_error_after_repeated_evidence(self):
        tracker = ObjectTracker()
        tracked = []

        for now, object_name in enumerate(('dog', 'car', 'car', 'car')):
            detection = self.detection(
                [10, 10, 40, 60],
                object_name=object_name,
            )
            tracked.extend(
                tracker.update([detection], camera_id=1, now=now),
            )

        self.assertEqual(
            [detection['object_name'] for detection in tracked],
            ['dog', 'dog', 'dog', 'car'],
        )
        self.assertFalse(tracked[0]['_track_confirmed'])
        self.assertFalse(tracked[2]['_track_confirmed'])
        self.assertTrue(tracked[3]['_track_confirmed'])


if __name__ == '__main__':
    unittest.main()
