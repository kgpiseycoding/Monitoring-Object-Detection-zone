import httpx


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

