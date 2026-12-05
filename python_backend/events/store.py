from datetime import datetime
import logging

from database.db import get_connection
from config.settings import SNAPSHOT_DIR

logger = logging.getLogger(__name__)


class EventStore:
    def get_events(self):
        with get_connection() as conn:
            rows = conn.execute('''
                SELECT e.*, c.name AS camera_name, z.name AS zone_name
                FROM detection_events e
                LEFT JOIN cameras c ON c.id = e.camera_id
                LEFT JOIN zones z ON z.id = e.zone_id
                ORDER BY e.id DESC
            ''').fetchall()
            return [dict(row) for row in rows]

    def get_event(self, event_id: int):
        with get_connection() as conn:
            row = conn.execute('''
                SELECT e.*, c.name AS camera_name, z.name AS zone_name
                FROM detection_events e
                LEFT JOIN cameras c ON c.id = e.camera_id
                LEFT JOIN zones z ON z.id = e.zone_id
                WHERE e.id = ?
            ''', (event_id,)).fetchone()
            return dict(row) if row else None

    def add_event(self, payload: dict, snapshot_bytes=None):
        with get_connection() as conn:
            cursor = conn.execute(
                '''
                INSERT INTO detection_events (
                    camera_id, zone_id, object_name, tracking_id, confidence,
                    event_type, timestamp, snapshot_path, video_path
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    payload['camera_id'],
                    payload.get('zone_id'),
                    payload['object_name'],
                    payload['tracking_id'],
                    float(payload['confidence']),
                    payload['event_type'],
                    payload.get('timestamp', datetime.utcnow().isoformat()),
                    payload.get('snapshot_path'),
                    payload.get('video_path'),
                ),
            )
            event_id = cursor.lastrowid
            snapshot_path = None
            if snapshot_bytes:
                filename = f'event_{event_id}.jpg'
                path = SNAPSHOT_DIR / filename
                temporary_path = SNAPSHOT_DIR / f'.{filename}.tmp'
                try:
                    temporary_path.write_bytes(snapshot_bytes)
                    temporary_path.replace(path)
                    snapshot_path = filename
                    conn.execute(
                        'UPDATE detection_events SET snapshot_path = ? WHERE id = ?',
                        (snapshot_path, event_id),
                    )
                except OSError:
                    logger.exception(
                        'Unable to save snapshot for detection event %s',
                        event_id,
                    )
                    temporary_path.unlink(missing_ok=True)
            conn.commit()
            row = conn.execute(
                'SELECT * FROM detection_events WHERE id = ?',
                (event_id,),
            ).fetchone()
            return dict(row)

    def update_video_path(self, event_id: int, video_path: str):
        with get_connection() as conn:
            conn.execute(
                'UPDATE detection_events SET video_path = ? WHERE id = ?',
                (video_path, event_id),
            )
            conn.commit()
