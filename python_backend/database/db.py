import json
import sqlite3

from config.settings import DB_PATH


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exception_type, exception, traceback):
        try:
            return super().__exit__(exception_type, exception, traceback)
        finally:
            self.close()


def get_connection():
    conn = sqlite3.connect(DB_PATH, factory=ClosingConnection)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS cameras (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            source_url TEXT NOT NULL,
            camera_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'disconnected',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS zones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            camera_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            zone_type TEXT NOT NULL,
            coordinates TEXT NOT NULL,
            color TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            selected_categories TEXT NOT NULL DEFAULT '[]',
            alert_enabled INTEGER NOT NULL DEFAULT 1,
            telegram_enabled INTEGER NOT NULL DEFAULT 0
        );
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS detection_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            camera_id INTEGER NOT NULL,
            zone_id INTEGER,
            object_name TEXT NOT NULL,
            tracking_id INTEGER NOT NULL,
            confidence REAL NOT NULL,
            event_type TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            snapshot_path TEXT,
            video_path TEXT
        );
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS detection_statistics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            camera_id INTEGER,
            object_name TEXT NOT NULL,
            detection_count INTEGER NOT NULL,
            timestamp TEXT NOT NULL
        );
    ''')
    zone_columns = {
        row['name'] for row in conn.execute('PRAGMA table_info(zones)').fetchall()
    }
    if 'telegram_enabled' not in zone_columns:
        conn.execute(
            'ALTER TABLE zones ADD COLUMN telegram_enabled INTEGER NOT NULL DEFAULT 0'
        )
    event_columns = {
        row['name']
        for row in conn.execute(
            'PRAGMA table_info(detection_events)'
        ).fetchall()
    }
    if 'video_path' not in event_columns:
        conn.execute(
            'ALTER TABLE detection_events ADD COLUMN video_path TEXT'
        )
    conn.commit()

    cursor = conn.execute('SELECT COUNT(*) FROM cameras')
    if cursor.fetchone()[0] == 0:
        conn.execute(
            'INSERT INTO cameras (name, source_url, camera_type, status) VALUES (?, ?, ?, ?)',
            ('Mac Camera', '0', 'usb', 'disconnected'),
        )
        conn.execute(
            'INSERT INTO cameras (name, source_url, camera_type, status) VALUES (?, ?, ?, ?)',
            ('Secondary Camera', 'rtsp://example.com/camera2', 'rtsp', 'disconnected'),
        )
        conn.execute(
            'INSERT INTO zones (camera_id, name, zone_type, coordinates, color, enabled, selected_categories, alert_enabled) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (1, 'Restricted Entry', 'rectangle', json.dumps([0.1, 0.1, 0.8, 0.8]), '#EF4444', 1, json.dumps([]), 1),
        )
    conn.commit()
    conn.close()


def execute(query, params=()):
    conn = get_connection()
    try:
        conn.execute(query, params)
        conn.commit()
        return conn.total_changes
    finally:
        conn.close()
