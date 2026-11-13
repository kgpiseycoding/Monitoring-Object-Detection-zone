import json

from database.db import get_connection


class ZoneManager:
    @staticmethod
    def _normalize_zone(zone: dict):
        zone['coordinates'] = json.loads(zone['coordinates']) if zone['coordinates'] else []
        zone['selected_categories'] = json.loads(zone['selected_categories']) if zone['selected_categories'] else []
        zone['enabled'] = bool(zone.get('enabled', False))
        zone['alert_enabled'] = bool(zone.get('alert_enabled', False))
        zone['telegram_enabled'] = bool(zone.get('telegram_enabled', False))
        return zone

    def list_zones(self):
        with get_connection() as conn:
            rows = conn.execute('SELECT * FROM zones ORDER BY id').fetchall()
            return [self._normalize_zone(dict(row)) for row in rows]

    def get_zone(self, zone_id: int):
        with get_connection() as conn:
            row = conn.execute('SELECT * FROM zones WHERE id = ?', (zone_id,)).fetchone()
            if not row:
                return None
            return self._normalize_zone(dict(row))

    def create_zone(self, payload: dict):
        with get_connection() as conn:
            cursor = conn.execute(
                '''
                INSERT INTO zones (camera_id, name, zone_type, coordinates, color, enabled, selected_categories, alert_enabled, telegram_enabled)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    payload['camera_id'],
                    payload['name'],
                    payload['zone_type'],
                    json.dumps(payload.get('coordinates', [])),
                    payload.get('color', '#4ADE80'),
                    int(payload.get('enabled', True)),
                    json.dumps(payload.get('selected_categories', [])),
                    int(payload.get('alert_enabled', True)),
                    int(payload.get('telegram_enabled', False)),
                ),
            )
            conn.commit()
            row = conn.execute('SELECT * FROM zones WHERE id = ?', (cursor.lastrowid,)).fetchone()
            return self._normalize_zone(dict(row))

    def update_zone(self, zone_id: int, payload: dict):
        if not payload:
            return self.get_zone(zone_id)
        fields = []
        values = []
        for key, value in payload.items():
            if key in {'id'}:
                continue
            if key == 'coordinates':
                value = json.dumps(value)
            if key == 'selected_categories':
                value = json.dumps(value)
            if key in {'enabled', 'alert_enabled', 'telegram_enabled'}:
                value = int(value)
            fields.append(f'{key} = ?')
            values.append(value)
        if not fields:
            return self.get_zone(zone_id)
        values.append(zone_id)
        with get_connection() as conn:
            conn.execute(f'UPDATE zones SET {", ".join(fields)} WHERE id = ?', tuple(values))
            conn.commit()
        return self.get_zone(zone_id)

    def delete_zone(self, zone_id: int):
        with get_connection() as conn:
            conn.execute('DELETE FROM zones WHERE id = ?', (zone_id,))
            conn.commit()
        return True
