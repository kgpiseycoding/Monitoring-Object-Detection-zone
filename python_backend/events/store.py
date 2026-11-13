from datetime import datetime

from database.db import get_connection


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

    def add_event(self, payload: dict):
        with get_connection() as conn:
            cursor = conn.execute(
                '''
                INSERT INTO detection_events (camera_id, zone_id, object_name, tracking_id, confidence, event_type, timestamp, snapshot_path)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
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
                ),
            )
            conn.commit()
            row = conn.execute('SELECT * FROM detection_events WHERE id = ?', (cursor.lastrowid,)).fetchone()
            return dict(row)
