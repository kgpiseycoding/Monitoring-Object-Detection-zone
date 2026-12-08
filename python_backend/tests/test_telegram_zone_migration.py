import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from database import db


class TelegramZoneMigrationTests(unittest.TestCase):
    def test_seed_zone_catches_all_object_classes(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / 'new.db'
            with patch.object(db, 'DB_PATH', database_path):
                db.init_db()

            connection = sqlite3.connect(database_path)
            selected_categories = connection.execute(
                'SELECT selected_categories FROM zones WHERE name = ?',
                ('Restricted Entry',),
            ).fetchone()[0]
            connection.close()

        self.assertEqual(selected_categories, '[]')

    def test_existing_zone_table_gets_disabled_telegram_column(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / 'legacy.db'
            connection = sqlite3.connect(database_path)
            connection.execute('''
                CREATE TABLE zones (
                    id INTEGER PRIMARY KEY,
                    camera_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    zone_type TEXT NOT NULL,
                    coordinates TEXT NOT NULL,
                    color TEXT NOT NULL,
                    enabled INTEGER NOT NULL,
                    selected_categories TEXT NOT NULL,
                    alert_enabled INTEGER NOT NULL
                )
            ''')
            connection.execute(
                '''
                INSERT INTO zones (
                    camera_id, name, zone_type, coordinates, color,
                    enabled, selected_categories, alert_enabled
                ) VALUES (1, 'Existing zone', 'rectangle', '[0,0,1,1]',
                          '#4ADE80', 1, '[]', 1)
                '''
            )
            connection.commit()
            connection.close()

            with patch.object(db, 'DB_PATH', database_path):
                db.init_db()

            connection = sqlite3.connect(database_path)
            column_names = {
                row[1] for row in connection.execute('PRAGMA table_info(zones)')
            }
            telegram_value = connection.execute(
                'SELECT telegram_enabled FROM zones WHERE name = ?',
                ('Existing zone',),
            ).fetchone()[0]
            connection.close()

        self.assertIn('telegram_enabled', column_names)
        self.assertEqual(telegram_value, 0)


if __name__ == '__main__':
    unittest.main()
