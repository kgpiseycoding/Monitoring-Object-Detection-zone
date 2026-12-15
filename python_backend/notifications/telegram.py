import asyncio
import logging
import os

from dotenv import set_key, unset_key
import httpx

from config.settings import DATA_DIR

logger = logging.getLogger(__name__)


def get_telegram_settings():
    token = os.getenv('TELEGRAM_BOT_TOKEN', '')
    chat_id = os.getenv('TELEGRAM_CHAT_ID', '')
    return {
        'telegram_configured': bool(token and chat_id),
        'telegram_chat_id': chat_id,
    }


def update_telegram_settings(token=None, chat_id=None, clear=False):
    env_path = DATA_DIR / '.env'
    env_path.parent.mkdir(parents=True, exist_ok=True)
    if clear:
        for key in ('TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID'):
            unset_key(env_path, key)
            os.environ.pop(key, None)
    else:
        if token is not None:
            if not set_key(env_path, 'TELEGRAM_BOT_TOKEN', token):
                raise OSError('Could not save Telegram bot token.')
            os.environ['TELEGRAM_BOT_TOKEN'] = token
        if chat_id is not None:
            if not set_key(env_path, 'TELEGRAM_CHAT_ID', chat_id):
                raise OSError('Could not save Telegram chat ID.')
            os.environ['TELEGRAM_CHAT_ID'] = chat_id
    if env_path.exists():
        env_path.chmod(0o600)


class TelegramMediaQueue(asyncio.Queue):
    def __init__(self):
        super().__init__()

    def put_photo_nowait(self, photo, caption):
        self.put_nowait(('photo', photo, caption))

    def put_video_nowait(self, video_path, caption):
        self.put_nowait(('video', video_path, caption))


TelegramPhotoQueue = TelegramMediaQueue


class TelegramNotifier:
    def __init__(self):
        if not self.enabled:
            logger.info(
                'Telegram notifications are disabled; configure '
                'TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to enable them.'
            )

    @property
    def enabled(self):
        return bool(
            os.getenv('TELEGRAM_BOT_TOKEN')
            and os.getenv('TELEGRAM_CHAT_ID')
        )

    def send_test_message(self) -> tuple[bool, str]:
        token = os.getenv('TELEGRAM_BOT_TOKEN')
        chat_id = os.getenv('TELEGRAM_CHAT_ID')
        if not token or not chat_id:
            return False, 'Telegram bot token or chat ID is not configured.'

        url = f'https://api.telegram.org/bot{token}/sendMessage'
        try:
            response = httpx.post(
                url,
                json={
                    'chat_id': chat_id,
                    'text': 'Live Monitoring Telegram test successful.',
                },
                timeout=10.0,
            )
        except httpx.HTTPError as error:
            return False, f'Telegram connection failed: {type(error).__name__}'

        try:
            result = response.json()
        except ValueError:
            result = None

        description = (
            result.get('description')
            if isinstance(result, dict)
            else None
        )
        if not response.is_success or not isinstance(result, dict) or result.get('ok') is not True:
            return False, description or f'Telegram returned HTTP {response.status_code}'
        return True, 'Telegram test message sent.'

    def send_photo(self, photo: bytes, caption: str) -> bool:
        token = os.getenv('TELEGRAM_BOT_TOKEN')
        chat_id = os.getenv('TELEGRAM_CHAT_ID')
        if not token or not chat_id or not photo:
            return False

        url = f'https://api.telegram.org/bot{token}/sendPhoto'
        try:
            response = httpx.post(
                url,
                data={'chat_id': chat_id, 'caption': caption[:1024]},
                files={'photo': ('detection.jpg', photo, 'image/jpeg')},
                timeout=10.0,
            )
        except httpx.HTTPError as error:
            logger.error(
                'Telegram photo delivery failed (%s).',
                type(error).__name__,
            )
            return False

        try:
            result = response.json()
        except ValueError:
            result = None

        description = (
            result.get('description')
            if isinstance(result, dict)
            else None
        )

        if not response.is_success:
            logger.error(
                'Telegram photo delivery failed (HTTP %s): %s',
                response.status_code,
                description or 'no error description',
            )
            return False

        if not isinstance(result, dict) or result.get('ok') is not True:
            logger.error(
                'Telegram rejected a sendPhoto request: %s',
                description or 'no error description',
            )
            return False
        return True

    def send_video(self, video_path, caption: str) -> bool:
        token = os.getenv('TELEGRAM_BOT_TOKEN')
        chat_id = os.getenv('TELEGRAM_CHAT_ID')
        path = os.fspath(video_path)
        if not token or not chat_id or not os.path.isfile(path):
            return False

        url = f'https://api.telegram.org/bot{token}/sendVideo'
        try:
            with open(path, 'rb') as video_file:
                response = httpx.post(
                    url,
                    data={'chat_id': chat_id, 'caption': caption[:1024]},
                    files={
                        'video': (
                            os.path.basename(path),
                            video_file,
                            'video/mp4',
                        ),
                    },
                    timeout=60.0,
                )
        except (OSError, httpx.HTTPError) as error:
            logger.error(
                'Telegram video delivery failed (%s).',
                type(error).__name__,
            )
            return False

        try:
            result = response.json()
        except ValueError:
            result = None
        description = (
            result.get('description')
            if isinstance(result, dict)
            else None
        )
        if not response.is_success:
            logger.error(
                'Telegram video delivery failed (HTTP %s): %s',
                response.status_code,
                description or 'no error description',
            )
            return False
        if not isinstance(result, dict) or result.get('ok') is not True:
            logger.error(
                'Telegram rejected a sendVideo request: %s',
                description or 'no error description',
            )
            return False
        return True
