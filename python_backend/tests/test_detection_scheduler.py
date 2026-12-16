import unittest
from unittest.mock import patch

from main import _detection_loop_sleep_duration


class DetectionSchedulerTests(unittest.TestCase):
    def test_sleeps_for_remaining_interval_after_fast_pass(self):
        with patch('main.DETECTION_LOOP_INTERVAL_SECONDS', 0.1):
            self.assertAlmostEqual(
                _detection_loop_sleep_duration(0.04),
                0.06,
            )

    def test_slow_pass_does_not_get_an_extra_cooldown(self):
        with patch('main.DETECTION_LOOP_INTERVAL_SECONDS', 0.1):
            self.assertEqual(_detection_loop_sleep_duration(0.5), 0.0)


if __name__ == '__main__':
    unittest.main()
