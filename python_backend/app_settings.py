from database.db import get_connection


DEFAULT_SETTINGS = {
    'alert_notifications': True,
    'restricted_zone_protection': True,
    'confidence_threshold': 0.35,
}


class AppSettings:
    def get(self):
        conn = get_connection()
        try:
            conn.execute(
                '''
                CREATE TABLE IF NOT EXISTS app_settings (
                    name TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                '''
            )
            conn.commit()
            values = {
                row['name']: row['value']
                for row in conn.execute(
                    'SELECT name, value FROM app_settings'
                ).fetchall()
            }
            return {
                'alert_notifications': values.get(
                    'alert_notifications',
                    'true',
                ) == 'true',
                'restricted_zone_protection': values.get(
                    'restricted_zone_protection',
                    'true',
                ) == 'true',
                'confidence_threshold': float(
                    values.get(
                        'confidence_threshold',
                        str(DEFAULT_SETTINGS['confidence_threshold']),
                    )
                ),
            }
        finally:
            conn.close()

    def update(self, changes):
        unknown = set(changes) - set(DEFAULT_SETTINGS)
        if unknown:
            raise ValueError(f'Unknown settings: {", ".join(sorted(unknown))}')
        if 'alert_notifications' in changes and not isinstance(
            changes['alert_notifications'],
            bool,
        ):
            raise ValueError('alert_notifications must be a boolean')
        if 'restricted_zone_protection' in changes and not isinstance(
            changes['restricted_zone_protection'],
            bool,
        ):
            raise ValueError('restricted_zone_protection must be a boolean')
        if 'confidence_threshold' in changes:
            threshold = changes['confidence_threshold']
            if (
                isinstance(threshold, bool)
                or not isinstance(threshold, (int, float))
                or not 0.05 <= threshold <= 0.95
            ):
                raise ValueError(
                    'confidence_threshold must be between 0.05 and 0.95'
                )

        conn = get_connection()
        try:
            conn.execute(
                '''
                CREATE TABLE IF NOT EXISTS app_settings (
                    name TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                '''
            )
            for name, value in changes.items():
                conn.execute(
                    'INSERT OR REPLACE INTO app_settings (name, value) VALUES (?, ?)',
                    (name, str(value).lower()),
                )
            conn.commit()
        finally:
            conn.close()
        return self.get()


app_settings = AppSettings()
