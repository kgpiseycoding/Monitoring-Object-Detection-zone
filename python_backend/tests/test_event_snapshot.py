import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from api.routes import get_event_snapshot
from database import db
from events.store import EventStore


class EventSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        database_path = root / 'events.db'
        database_path.touch()
        self.database_patch = patch('database.db.DB_PATH', database_path)
        self.snapshot_dir_patch = patch(
            'events.store.SNAPSHOT_DIR',
            root / 'snapshots',
        )
        self.api_snapshot_dir_patch = patch(
            'api.routes.SNAPSHOT_DIR',
            root / 'snapshots',
        )
        self.database_patch.start()
        self.snapshot_dir = self.snapshot_dir_patch.start()
        self.api_snapshot_dir_patch.start()
        self.snapshot_dir.mkdir()
        db.init_db()
        self.store = EventStore()

    def tearDown(self):
        self.api_snapshot_dir_patch.stop()
        self.snapshot_dir_patch.stop()
        self.database_patch.stop()
        self.temp_dir.cleanup()

    def test_event_snapshot_is_saved_and_returned_with_event(self):
        event = self.store.add_event(
            {
                'camera_id': 1,
                'zone_id': 1,
                'object_name': 'person',
                'tracking_id': 7,
                'confidence': 0.9,
                'event_type': 'ENTER',
                'timestamp': '2026-11-17T01:00:00',
            },
            snapshot_bytes=b'captured-jpeg',
        )

        self.assertEqual(event['snapshot_path'], f"event_{event['id']}.jpg")
        self.assertEqual(
            (self.snapshot_dir / event['snapshot_path']).read_bytes(),
            b'captured-jpeg',
        )
        self.assertEqual(
            self.store.get_event(event['id'])['snapshot_path'],
            event['snapshot_path'],
        )
        snapshot_response = get_event_snapshot(event['id'])
        self.assertEqual(
            Path(snapshot_response.path),
            (self.snapshot_dir / event['snapshot_path']).resolve(),
        )
        self.assertEqual(snapshot_response.media_type, 'image/jpeg')


if __name__ == '__main__':
    unittest.main()
