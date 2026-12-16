import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app_settings import AppSettings, DEFAULT_SETTINGS
from api.routes import SettingsUpdate, get_settings, update_settings


class AppSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / 'settings.db'
        self.database_path.touch()
        self.database_patch = patch('database.db.DB_PATH', self.database_path)
        self.database_patch.start()
        self.settings = AppSettings()

    def tearDown(self):
        self.database_patch.stop()
        self.temp_dir.cleanup()

    def test_defaults_are_available_and_updates_persist(self):
        self.assertEqual(self.settings.get(), DEFAULT_SETTINGS)
        self.assertEqual(self.settings.get()['confidence_threshold'], 0.5)

        updated = self.settings.update({
            'alert_notifications': False,
            'restricted_zone_protection': False,
            'confidence_threshold': 0.6,
        })

        self.assertEqual(
            updated,
            {
                'alert_notifications': False,
                'restricted_zone_protection': False,
                'confidence_threshold': 0.6,
            },
        )
        self.assertEqual(self.settings.get(), updated)

    def test_rejects_out_of_range_threshold(self):
        with self.assertRaisesRegex(ValueError, 'between 0.05 and 0.95'):
            self.settings.update({'confidence_threshold': 1.0})

    def test_settings_api_returns_and_updates_saved_values(self):
        response = update_settings(
            SettingsUpdate(confidence_threshold=0.6),
        )

        self.assertEqual(response['confidence_threshold'], 0.6)
        self.assertEqual(get_settings(), response)

    @patch(
        'api.routes.get_telegram_settings',
        return_value={
            'telegram_configured': True,
            'telegram_chat_id': '-12345',
        },
    )
    @patch('api.routes.update_telegram_settings')
    def test_settings_api_stores_telegram_credentials_without_returning_token(
        self,
        update_telegram,
        _get_telegram,
    ):
        response = update_settings(
            SettingsUpdate(
                telegram_bot_token='private-token',
                telegram_chat_id='-12345',
            ),
        )

        update_telegram.assert_called_once_with(
            token='private-token',
            chat_id='-12345',
            clear=False,
        )
        self.assertNotIn('telegram_bot_token', response)
        self.assertEqual(response['telegram_chat_id'], '-12345')
        self.assertTrue(response['telegram_configured'])


if __name__ == '__main__':
    unittest.main()
