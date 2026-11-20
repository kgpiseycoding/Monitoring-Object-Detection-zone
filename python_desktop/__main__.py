import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from .window import MainWindow


ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / 'python_backend'
LOCAL_API_URL = 'http://127.0.0.1:8000'


def _data_directory():
    if os.name == 'nt':
        base = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local'))
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Application Support'
    else:
        base = Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share'))
    return base / 'Live Monitoring'


def _is_api_ready(url):
    try:
        with urllib.request.urlopen(f'{url.rstrip("/")}/health', timeout=2) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _start_local_api(api_url, data_dir):
    parts = urlsplit(api_url)
    if (
        parts.scheme not in {'http', 'https'}
        or parts.hostname not in {'127.0.0.1', 'localhost'}
        or parts.port != 8000
        or parts.path not in {'', '/'}
    ):
        return None, None
    if _is_api_ready(api_url):
        return None, None
    if not BACKEND_DIR.is_dir():
        raise RuntimeError(f'Backend folder is missing: {BACKEND_DIR}')

    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = data_dir / 'backend.log'
    environment = os.environ.copy()
    environment['LIVE_MONITORING_DATA_DIR'] = str(data_dir)
    environment['YOLO_CONFIG_DIR'] = str(data_dir / 'ultralytics')
    with log_path.open('a', encoding='utf-8') as log:
        process = subprocess.Popen(
            [
                sys.executable,
                '-m',
                'uvicorn',
                'main:app',
                '--host',
                '127.0.0.1',
                '--port',
                '8000',
            ],
            cwd=BACKEND_DIR,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    for _ in range(300):
        if _is_api_ready(api_url):
            return process, log_path
        if process.poll() is not None:
            break
        time.sleep(1)
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
    try:
        log_tail = '\n'.join(log_path.read_text(encoding='utf-8').splitlines()[-30:])
    except OSError:
        log_tail = 'Backend log could not be read.'
    raise RuntimeError(
        f'The local API failed to start. Log: {log_path}\n\n{log_tail}',
    )


def main():
    data_dir = _data_directory()
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('LIVE_MONITORING_DATA_DIR', str(data_dir))
    os.environ.setdefault('YOLO_CONFIG_DIR', str(data_dir / 'ultralytics'))

    app = QApplication(sys.argv)
    app.setApplicationName('Live Monitoring')
    app.setOrganizationName('LiveMonitoring')
    saved_settings = QSettings('LiveMonitoring', 'LiveMonitoring')
    api_url = saved_settings.value('api_base_url', LOCAL_API_URL)
    api_process = None
    try:
        api_process, _ = _start_local_api(api_url, data_dir)
        window = MainWindow(api_url)
        window.showMaximized()
        return app.exec()
    except Exception as error:
        QMessageBox.critical(None, 'Live Monitoring could not start', str(error))
        return 1
    finally:
        if api_process is not None and api_process.poll() is None:
            api_process.terminate()
            try:
                api_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                api_process.kill()
                api_process.wait()


if __name__ == '__main__':
    raise SystemExit(main())
