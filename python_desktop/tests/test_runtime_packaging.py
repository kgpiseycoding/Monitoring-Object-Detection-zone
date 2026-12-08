import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from python_desktop import __main__ as desktop_main


class RuntimePackagingTests(unittest.TestCase):
    def test_source_backend_command_uses_python_module(self):
        with patch.object(sys, 'frozen', False, create=True):
            self.assertEqual(
                desktop_main._backend_command(),
                [sys.executable, '-m', 'python_desktop', '--backend'],
            )

    def test_frozen_backend_command_relaunches_application_executable(self):
        with patch.object(sys, 'frozen', True, create=True):
            self.assertEqual(
                desktop_main._backend_command(),
                [sys.executable, '--backend'],
            )

    def test_backend_argument_dispatches_before_loading_the_gui(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir) / 'runtime-data'
            with (
                patch.object(
                    desktop_main,
                    '_data_directory',
                    return_value=data_dir,
                ),
                patch.object(
                    desktop_main,
                    '_run_backend',
                    return_value=0,
                ) as run,
                patch.object(sys, 'argv', ['python_desktop', '--backend']),
            ):
                self.assertEqual(desktop_main.main(), 0)

            run.assert_called_once_with(data_dir)


if __name__ == '__main__':
    unittest.main()
