import httpx
from PySide6.QtCore import QObject, QThread, Signal, Slot


class _ApiTask(QThread):
    result_ready = Signal(object, object, object)
    task_finished = Signal(object)

    def __init__(self, operation, parent=None):
        super().__init__(parent)
        self.operation = operation

    def run(self):
        try:
            result = self.operation()
        except Exception as error:
            self.result_ready.emit(self, None, str(error))
        else:
            self.result_ready.emit(self, result, None)
        finally:
            self.task_finished.emit(self)


class ApiTaskManager(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._workers = set()
        self._callbacks = {}

    def submit(self, operation, on_success, on_error):
        worker = _ApiTask(operation, self)
        self._workers.add(worker)
        self._callbacks[worker] = (on_success, on_error)
        worker.result_ready.connect(self._on_result)
        worker.task_finished.connect(self._on_task_finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def wait(self):
        for worker in tuple(self._workers):
            worker.wait()

    @Slot(object, object, object)
    def _on_result(self, worker, result, error):
        callbacks = self._callbacks.get(worker)
        if callbacks is None:
            return
        on_success, on_error = callbacks
        if error is not None:
            on_error(error)
        else:
            on_success(result)

    @Slot(object)
    def _on_task_finished(self, worker):
        self._workers.discard(worker)
        self._callbacks.pop(worker, None)


class ApiClient:
    def __init__(self, base_url='http://127.0.0.1:8000'):
        self.base_url = base_url.rstrip('/')
        self._client = httpx.Client(timeout=8)

    def close(self):
        self._client.close()

    def set_base_url(self, value):
        self.base_url = value.rstrip('/')

    def request(self, method, path, **kwargs):
        try:
            response = self._client.request(
                method,
                f'{self.base_url}{path}',
                **kwargs,
            )
        except httpx.HTTPError as error:
            raise RuntimeError(f'Could not reach the backend: {error}') from error
        if not response.is_success:
            try:
                detail = response.json().get('detail')
            except (ValueError, AttributeError):
                detail = None
            message = detail or f'HTTP {response.status_code}'
            raise RuntimeError(message)
        if response.content:
            return response.json()
        return None

    def get(self, path):
        return self.request('GET', path)

    def post(self, path, payload=None):
        return self.request('POST', path, json=payload)

    def put(self, path, payload=None):
        return self.request('PUT', path, json=payload)

    def delete(self, path):
        return self.request('DELETE', path)

    def load_dashboard(self):
        return {
            'cameras': self.get('/api/cameras'),
            'zones': self.get('/api/zones'),
            'events': self.get('/api/events'),
            'statistics': self.get('/api/statistics'),
            'settings': self.get('/api/settings'),
        }

    def snapshot(self, event_id):
        response = self._client.get(
            f'{self.base_url}/api/events/{event_id}/snapshot',
        )
        if response.status_code == 404:
            return None
        if not response.is_success:
            raise RuntimeError(f'Could not load snapshot (HTTP {response.status_code})')
        return response.content

    def video_url(self, event_id):
        return f'{self.base_url}/api/events/{event_id}/video'

