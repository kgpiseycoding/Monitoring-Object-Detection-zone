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


if __name__ == '__main__':
    unittest.main()
