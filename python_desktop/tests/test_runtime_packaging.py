import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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

    def test_source_backend_starts_from_repository_root(self):
        process = Mock()
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(sys, 'frozen', False, create=True),
                patch.object(
                    desktop_main,
                    '_is_api_ready',
                    side_effect=(False, True),
                ),
                patch.object(
                    desktop_main.subprocess,
                    'Popen',
                    return_value=process,
                ) as popen,
            ):
                started_process, _ = desktop_main._start_local_api(
                    desktop_main.LOCAL_API_URL,
                    Path(temp_dir),
                )

        self.assertIs(started_process, process)
        self.assertEqual(popen.call_args.kwargs['cwd'], desktop_main.ROOT_DIR)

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
