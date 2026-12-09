import logging
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlsplit


ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / 'python_backend'
LOCAL_API_URL = 'http://127.0.0.1:8000'
logger = logging.getLogger(__name__)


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


def _configure_logging(data_dir, log_name):
    log_path = data_dir / log_name
    handler = RotatingFileHandler(
        log_path,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding='utf-8',
    )
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(name)s: %(message)s',
        handlers=[handler],
        force=True,
    )


def _log_uncaught_exception(exception_type, exception, traceback):
    logger.critical(
        'Uncaught application exception',
        exc_info=(exception_type, exception, traceback),
    )
    if sys.stderr is not None:
        sys.__excepthook__(exception_type, exception, traceback)


def _backend_command():
    if getattr(sys, 'frozen', False):
        return [sys.executable, '--backend']
    return [sys.executable, '-m', 'python_desktop', '--backend']


def _run_backend(data_dir):
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ['LIVE_MONITORING_DATA_DIR'] = str(data_dir)
    os.environ['YOLO_CONFIG_DIR'] = str(data_dir / 'ultralytics')
    _configure_logging(data_dir, 'backend.log')
    try:
        logger.info('Loading local API modules.')
        if not getattr(sys, 'frozen', False):
            sys.path.insert(0, str(BACKEND_DIR))
        import uvicorn
        import main as backend_main

        logger.info('Local API modules loaded; starting server.')
        uvicorn.run(
            backend_main.app,
            host='127.0.0.1',
            port=8000,
            log_config=None,
        )
    except Exception:
        logger.exception('Local API process failed')
        raise
    return 0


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
    if not getattr(sys, 'frozen', False) and not BACKEND_DIR.is_dir():
        raise RuntimeError(f'Backend folder is missing: {BACKEND_DIR}')

    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = data_dir / 'backend.log'
    environment = os.environ.copy()
    environment['LIVE_MONITORING_DATA_DIR'] = str(data_dir)
    environment['YOLO_CONFIG_DIR'] = str(data_dir / 'ultralytics')
    process = subprocess.Popen(
        _backend_command(),
        cwd=None if getattr(sys, 'frozen', False) else ROOT_DIR,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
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
    if '--backend' in sys.argv[1:]:
        return _run_backend(data_dir)

    _configure_logging(data_dir, 'desktop.log')
    sys.excepthook = _log_uncaught_exception
    os.environ.setdefault('LIVE_MONITORING_DATA_DIR', str(data_dir))
    os.environ.setdefault('YOLO_CONFIG_DIR', str(data_dir / 'ultralytics'))

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .window import MainWindow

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
        logger.exception('Desktop application failed to start')
        QMessageBox.critical(
            None,
            'Live Monitoring could not start',
            f'{error}\n\nLog file: {data_dir / "desktop.log"}',
        )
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
