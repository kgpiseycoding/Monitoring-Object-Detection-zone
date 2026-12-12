import unittest
from unittest.mock import patch

from main import _detection_loop_sleep_duration


class DetectionSchedulerTests(unittest.TestCase):
    def test_sleeps_for_remaining_interval_after_fast_pass(self):
        with patch('main.DETECTION_LOOP_INTERVAL_SECONDS', 0.2):
            self.assertAlmostEqual(
                _detection_loop_sleep_duration(0.08),
                0.12,
            )

    def test_slow_pass_gets_cooldown_before_next_inference(self):
        with patch('main.DETECTION_LOOP_INTERVAL_SECONDS', 0.2):
            self.assertEqual(_detection_loop_sleep_duration(0.5), 0.2)


if __name__ == '__main__':
    unittest.main()
