from database.db import get_connection


class CameraManager:
    def list_cameras(self):
        with get_connection() as conn:
            rows = conn.execute('SELECT * FROM cameras ORDER BY id').fetchall()
            return [dict(row) for row in rows]

    def get_camera(self, camera_id: int):
        with get_connection() as conn:
            row = conn.execute('SELECT * FROM cameras WHERE id = ?', (camera_id,)).fetchone()
            return dict(row) if row else None

    def create_camera(self, name: str, source_url: str, camera_type: str):
        with get_connection() as conn:
            cursor = conn.execute(
                'INSERT INTO cameras (name, source_url, camera_type, status) VALUES (?, ?, ?, ?)',
                (name, source_url, camera_type, 'disconnected'),
            )
            conn.commit()
            row = conn.execute('SELECT * FROM cameras WHERE id = ?', (cursor.lastrowid,)).fetchone()
            return dict(row)

    def update_camera(self, camera_id: int, payload: dict):
        fields = []
        values = []
        for key, value in payload.items():
            if key in {'id', 'created_at'}:
                continue
            fields.append(f'{key} = ?')
            values.append(value)
        if not fields:
            return self.get_camera(camera_id)
        values.append(camera_id)
        with get_connection() as conn:
            conn.execute(f'UPDATE cameras SET {", ".join(fields)} WHERE id = ?', tuple(values))
            conn.commit()
        return self.get_camera(camera_id)

    def delete_camera(self, camera_id: int):
        with get_connection() as conn:
            conn.execute('DELETE FROM cameras WHERE id = ?', (camera_id,))
            conn.execute('DELETE FROM zones WHERE camera_id = ?', (camera_id,))
            conn.commit()
        return True

    def connect_camera(self, camera_id: int):
        with get_connection() as conn:
            conn.execute('UPDATE cameras SET status = ? WHERE id = ?', ('connected', camera_id))
            conn.commit()
        return self.get_camera(camera_id)

    def disconnect_camera(self, camera_id: int):
        with get_connection() as conn:
            conn.execute('UPDATE cameras SET status = ? WHERE id = ?', ('disconnected', camera_id))
            conn.commit()
        return self.get_camera(camera_id)

    def disconnect_all(self):
        with get_connection() as conn:
            conn.execute(
                'UPDATE cameras SET status = ? WHERE status = ?',
                ('disconnected', 'connected'),
            )
            conn.commit()
