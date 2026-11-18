import asyncio
import logging
import os

import httpx


logger = logging.getLogger(__name__)


class TelegramPhotoQueue(asyncio.Queue):
    def __init__(self):
        super().__init__()

    def put_photo_nowait(self, photo, caption):
        self.put_nowait((photo, caption))


class TelegramNotifier:
    def __init__(self):
        self._token = os.getenv('TELEGRAM_BOT_TOKEN')
        self._chat_id = os.getenv('TELEGRAM_CHAT_ID')
        self.enabled = bool(self._token and self._chat_id)
        if not self.enabled:
            logger.info(
                'Telegram notifications are disabled; configure '
                'TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to enable them.'
            )

    def send_photo(self, photo: bytes, caption: str) -> bool:
        if not self.enabled or not photo:
            return False

        url = f'https://api.telegram.org/bot{self._token}/sendPhoto'
        try:
            response = httpx.post(
                url,
                data={'chat_id': self._chat_id, 'caption': caption[:1024]},
                files={'photo': ('detection.jpg', photo, 'image/jpeg')},
                timeout=10.0,
            )
        except httpx.HTTPError as error:
            logger.error(
                'Telegram photo delivery failed (%s).',
                type(error).__name__,
            )
            return False

        if not response.is_success:
            logger.error(
                'Telegram photo delivery failed (HTTP %s).',
                response.status_code,
            )
            return False

        try:
            result = response.json()
        except ValueError:
            logger.error('Telegram returned an invalid response for sendPhoto.')
            return False

        if not isinstance(result, dict) or result.get('ok') is not True:
            logger.error('Telegram rejected a sendPhoto request.')
            return False
        return True
