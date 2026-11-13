from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / 'data' / 'live_monitoring.db'
SNAPSHOT_DIR = BASE_DIR / 'snapshots'
API_HOST = '127.0.0.1'
API_PORT = 8000

DB_PATH.parent.mkdir(parents=True, exist_ok=True)
SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
