import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from camera.manager import CameraManager
from database import db


class CameraManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / 'monitoring.db'
        self.db_path_patcher = patch.object(db, 'DB_PATH', self.database_path)
        self.db_path_patcher.start()
        db.init_db()
        self.manager = CameraManager()

    def tearDown(self):
        self.db_path_patcher.stop()
        self.temp_dir.cleanup()

    def test_seeded_cameras_start_disconnected(self):
        self.assertTrue(
            all(
                camera['status'] == 'disconnected'
                for camera in self.manager.list_cameras()
            ),
        )

    def test_disconnect_all_clears_persisted_camera_state(self):
        for camera in self.manager.list_cameras():
            self.manager.connect_camera(camera['id'])

        self.manager.disconnect_all()

        self.assertTrue(
            all(
                camera['status'] == 'disconnected'
                for camera in self.manager.list_cameras()
            ),
        )


if __name__ == '__main__':
    unittest.main()
