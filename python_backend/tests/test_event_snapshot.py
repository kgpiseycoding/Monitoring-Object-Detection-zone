import asyncio
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.requests import Request

from api.routes import get_event_snapshot, get_event_video
from database import db
from events.store import EventStore


def _request_with_range(value=None):
    headers = [(b'range', value.encode())] if value else []
    return Request({'type': 'http', 'headers': headers})


async def _response_body(response):
    return b''.join([chunk async for chunk in response.body_iterator])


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
        self.api_video_dir_patch = patch(
            'api.routes.VIDEO_DIR',
            root / 'videos',
        )
        self.database_patch.start()
        self.snapshot_dir = self.snapshot_dir_patch.start()
        self.api_snapshot_dir_patch.start()
        self.video_dir = self.api_video_dir_patch.start()
        self.snapshot_dir.mkdir()
        self.video_dir.mkdir()
        connection = sqlite3.connect(database_path)
        try:
            connection.execute(
                '''
                CREATE TABLE detection_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    camera_id INTEGER NOT NULL,
                    zone_id INTEGER,
                    object_name TEXT NOT NULL,
                    tracking_id INTEGER NOT NULL,
                    confidence REAL NOT NULL,
                    event_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    snapshot_path TEXT
                )
                '''
            )
            connection.commit()
        finally:
            connection.close()
        db.init_db()
        self.store = EventStore()

    def test_existing_database_migrates_video_path_column(self):
        with db.get_connection() as connection:
            columns = {
                row['name']
                for row in connection.execute(
                    'PRAGMA table_info(detection_events)'
                ).fetchall()
            }

        self.assertIn('video_path', columns)
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute('SELECT 1')

    def tearDown(self):
        self.api_video_dir_patch.stop()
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

    def test_completed_event_video_is_stored_and_served(self):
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
        )
        video_path = 'visit_1.mp4'
        (self.video_dir / video_path).write_bytes(b'video-bytes')
        self.store.update_video_path(event['id'], video_path)

        updated = self.store.get_event(event['id'])
        response = get_event_video(event['id'], _request_with_range())

        self.assertEqual(updated['video_path'], video_path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.media_type, 'video/mp4')
        self.assertEqual(response.headers['accept-ranges'], 'bytes')
        self.assertEqual(
            asyncio.run(_response_body(response)),
            b'video-bytes',
        )

    def test_video_range_request_returns_partial_content(self):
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
        )
        video_path = 'visit_1.mp4'
        (self.video_dir / video_path).write_bytes(b'video-bytes')
        self.store.update_video_path(event['id'], video_path)

        response = get_event_video(
            event['id'],
            _request_with_range('bytes=2-5'),
        )

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.headers['content-range'], 'bytes 2-5/11')
        self.assertEqual(response.headers['content-length'], '4')
        self.assertEqual(asyncio.run(_response_body(response)), b'deo-')

    def test_unsatisfiable_video_range_returns_416(self):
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
        )
        video_path = 'visit_1.mp4'
        (self.video_dir / video_path).write_bytes(b'video-bytes')
        self.store.update_video_path(event['id'], video_path)

        response = get_event_video(
            event['id'],
            _request_with_range('bytes=50-60'),
        )

        self.assertEqual(response.status_code, 416)
        self.assertEqual(response.headers['content-range'], 'bytes */11')


if __name__ == '__main__':
    unittest.main()
