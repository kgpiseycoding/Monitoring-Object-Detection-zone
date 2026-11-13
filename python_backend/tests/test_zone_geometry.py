import unittest

from zones.geometry import detection_is_in_zone


class DetectionZoneGeometryTests(unittest.TestCase):
    def test_rectangle_contains_detection_center(self):
        zone = {
            'zone_type': 'rectangle',
            'coordinates': [0.1, 0.1, 0.8, 0.8],
        }
        self.assertTrue(
            detection_is_in_zone({'center_normalized': [0.5, 0.5]}, zone)
        )
        self.assertFalse(
            detection_is_in_zone({'center_normalized': [0.9, 0.5]}, zone)
        )

    def test_polygon_contains_detection_center(self):
        zone = {
            'zone_type': 'polygon',
            'coordinates': [0.1, 0.1, 0.9, 0.1, 0.5, 0.9],
        }
        self.assertTrue(
            detection_is_in_zone({'center_normalized': [0.5, 0.5]}, zone)
        )
        self.assertFalse(
            detection_is_in_zone({'center_normalized': [0.5, 0.95]}, zone)
        )

    def test_invalid_coordinates_do_not_match(self):
        detection = {'center_normalized': [0.5, 0.5]}
        self.assertFalse(
            detection_is_in_zone(
                detection,
                {'zone_type': 'rectangle', 'coordinates': [0.1, 0.2]},
            )
        )
        self.assertFalse(
            detection_is_in_zone(
                {'center_normalized': [1.5, 0.5]},
                {'zone_type': 'rectangle', 'coordinates': [0, 0, 1, 1]},
            )
        )


if __name__ == '__main__':
    unittest.main()
