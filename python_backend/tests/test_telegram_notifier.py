import os
import unittest
from unittest.mock import Mock, patch

from notifications.telegram import (
    TelegramPhotoQueue,
    TelegramNotifier,
)


class TelegramPhotoQueueTests(unittest.TestCase):
    def test_queues_every_photo_in_fifo_order(self):
        queue = TelegramPhotoQueue()
        queue.put_photo_nowait(b'first-photo', 'first')
        queue.put_photo_nowait(b'second-photo', 'second')
        queue.put_photo_nowait(b'third-photo', 'third')

        self.assertEqual(queue.qsize(), 3)
        self.assertEqual(queue.get_nowait(), (b'first-photo', 'first'))
        self.assertEqual(queue.get_nowait(), (b'second-photo', 'second'))
        self.assertEqual(queue.get_nowait(), (b'third-photo', 'third'))
        for _ in range(3):
            queue.task_done()


class TelegramNotifierTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_is_disabled_without_credentials(self):
        notifier = TelegramNotifier()
        self.assertFalse(notifier.enabled)
        self.assertFalse(notifier.send_photo(b'image', 'caption'))

    @patch.dict(
        os.environ,
        {'TELEGRAM_BOT_TOKEN': 'test-token', 'TELEGRAM_CHAT_ID': '12345'},
        clear=True,
    )
    @patch('notifications.telegram.httpx.post')
    def test_sends_photo_to_configured_chat(self, post):
        response = Mock(is_success=True)
        response.json.return_value = {'ok': True}
        post.return_value = response
        notifier = TelegramNotifier()

        self.assertTrue(notifier.send_photo(b'jpeg-bytes', 'Object detected'))
        self.assertEqual(
            post.call_args.kwargs['data'],
            {'chat_id': '12345', 'caption': 'Object detected'},
        )
        self.assertEqual(
            post.call_args.kwargs['files']['photo'],
            ('detection.jpg', b'jpeg-bytes', 'image/jpeg'),
        )

    @patch.dict(
        os.environ,
        {'TELEGRAM_BOT_TOKEN': 'test-token', 'TELEGRAM_CHAT_ID': '12345'},
        clear=True,
    )
    @patch('notifications.telegram.httpx.post')
    def test_reports_telegram_api_failure(self, post):
        post.return_value = Mock(is_success=False, status_code=400)
        notifier = TelegramNotifier()
        self.assertFalse(notifier.send_photo(b'jpeg-bytes', 'Object detected'))


if __name__ == '__main__':
    unittest.main()
