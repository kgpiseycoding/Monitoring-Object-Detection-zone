import unittest

import httpx

from python_desktop.api_client import ApiClient
from python_desktop.streams import websocket_url


class ApiClientTests(unittest.TestCase):
    def setUp(self):
        self.api = ApiClient('http://127.0.0.1:8000/')

    def tearDown(self):
        self.api.close()

    def test_builds_api_request_from_saved_base_url(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={'status': 'ok'})

        self.api._client = httpx.Client(transport=httpx.MockTransport(handler))

        self.assertEqual(self.api.get('/health'), {'status': 'ok'})
        self.assertEqual(str(requests[0].url), 'http://127.0.0.1:8000/health')

    def test_reports_backend_error_detail(self):
        self.api._client = httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    422,
                    json={'detail': 'Invalid setting'},
                ),
            ),
        )

        with self.assertRaisesRegex(RuntimeError, 'Invalid setting'):
            self.api.put('/api/settings', {'confidence_threshold': 2})

    def test_converts_http_api_url_to_websocket_url(self):
        self.assertEqual(
            websocket_url('https://monitor.example/api', '/ws/events'),
            'wss://monitor.example/ws/events',
        )


if __name__ == '__main__':
    unittest.main()
