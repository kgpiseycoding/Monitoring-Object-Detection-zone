import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(
    os.environ.get('LIVE_MONITORING_DATA_DIR', str(BASE_DIR))
)
DB_PATH = DATA_DIR / 'data' / 'live_monitoring.db'
SNAPSHOT_DIR = DATA_DIR / 'snapshots'
VIDEO_DIR = DATA_DIR / 'videos'
API_HOST = '127.0.0.1'
API_PORT = 8000

DB_PATH.parent.mkdir(parents=True, exist_ok=True)
SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
VIDEO_DIR.mkdir(parents=True, exist_ok=True)
