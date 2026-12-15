import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from notifications.telegram import (
    TelegramMediaQueue,
    TelegramNotifier,
)


class TelegramPhotoQueueTests(unittest.TestCase):
    def test_queues_every_photo_in_fifo_order(self):
        queue = TelegramMediaQueue()
        queue.put_photo_nowait(b'first-photo', 'first')
        queue.put_photo_nowait(b'second-photo', 'second')
        queue.put_photo_nowait(b'third-photo', 'third')

        self.assertEqual(queue.qsize(), 3)
        self.assertEqual(
            queue.get_nowait(),
            ('photo', b'first-photo', 'first'),
        )
        self.assertEqual(
            queue.get_nowait(),
            ('photo', b'second-photo', 'second'),
        )
        self.assertEqual(
            queue.get_nowait(),
            ('photo', b'third-photo', 'third'),
        )
        for _ in range(3):
            queue.task_done()

    def test_queues_completed_videos(self):
        queue = TelegramMediaQueue()
        queue.put_video_nowait('/tmp/visit.mp4', 'Person exited')

        self.assertEqual(
            queue.get_nowait(),
            ('video', '/tmp/visit.mp4', 'Person exited'),
        )
        queue.task_done()


class TelegramNotifierTests(unittest.TestCase):
    @patch.dict(
        os.environ,
        {'TELEGRAM_BOT_TOKEN': 'test-token', 'TELEGRAM_CHAT_ID': '12345'},
        clear=True,
    )
    @patch('notifications.telegram.httpx.post')
    def test_sends_connection_test_message(self, post):
        post.return_value = Mock(
            is_success=True,
            status_code=200,
        )
        post.return_value.json.return_value = {'ok': True}

        sent, detail = TelegramNotifier().send_test_message()

        self.assertTrue(sent)
        self.assertIn('sent', detail.lower())
        self.assertEqual(
            post.call_args.args,
            ('https://api.telegram.org/bottest-token/sendMessage',),
        )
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
    def test_sends_video_clip_to_configured_chat(self, post):
        response = Mock(is_success=True)
        response.json.return_value = {'ok': True}
        post.return_value = response
        notifier = TelegramNotifier()

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'visit.mp4'
            path.write_bytes(b'mp4-bytes')

            self.assertTrue(notifier.send_video(path, 'Person exited'))

        self.assertEqual(
            post.call_args.args,
            ('https://api.telegram.org/bottest-token/sendVideo',),
        )
        self.assertEqual(
            post.call_args.kwargs['files']['video'][0::2],
            ('visit.mp4', 'video/mp4'),
        )
        self.assertEqual(
            post.call_args.kwargs['data'],
            {'chat_id': '12345', 'caption': 'Person exited'},
        )

    @patch.dict(
        os.environ,
        {'TELEGRAM_BOT_TOKEN': 'test-token', 'TELEGRAM_CHAT_ID': '12345'},
        clear=True,
    )
    @patch('notifications.telegram.httpx.post')
    def test_reports_telegram_api_failure(self, post):
        post.return_value = Mock(
            is_success=False,
            status_code=400,
        )
        post.return_value.json.return_value = {
            'ok': False,
            'description': 'Bad Request: chat not found',
        }
        notifier = TelegramNotifier()

        with self.assertLogs('notifications.telegram', level='ERROR') as logs:
            self.assertFalse(
                notifier.send_photo(b'jpeg-bytes', 'Object detected'),
            )

        self.assertIn('chat not found', logs.output[0])

    @patch.dict(os.environ, {}, clear=True)
    def test_saves_credentials_privately_and_applies_them_without_restart(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch('notifications.telegram.DATA_DIR', Path(temp_dir)):
                from notifications.telegram import update_telegram_settings

                update_telegram_settings(
                    token='test-token',
                    chat_id='-12345',
                )
                env_path = Path(temp_dir) / '.env'
                if os.name != 'nt':
                    self.assertEqual(
                        env_path.stat().st_mode & 0o777,
                        0o600,
                    )
                notifier = TelegramNotifier()
                self.assertTrue(notifier.enabled)

                update_telegram_settings(clear=True)
                self.assertFalse(notifier.enabled)
                self.assertNotIn('TELEGRAM_BOT_TOKEN', os.environ)


if __name__ == '__main__':
    unittest.main()
