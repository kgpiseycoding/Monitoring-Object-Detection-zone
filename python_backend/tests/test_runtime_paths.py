import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class RuntimePathTests(unittest.TestCase):
    def test_data_directory_override_keeps_runtime_files_outside_source(self):
        backend_dir = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp_dir:
            environment = os.environ.copy()
            environment['LIVE_MONITORING_DATA_DIR'] = temp_dir
            result = subprocess.check_output(
                [
                    sys.executable,
                    '-c',
                    (
                        'from config.settings import DB_PATH, SNAPSHOT_DIR; '
                        'print(DB_PATH); print(SNAPSHOT_DIR)'
                    ),
                ],
                cwd=backend_dir,
                env=environment,
                text=True,
            )

            self.assertEqual(
                result.splitlines(),
                [
                    str(Path(temp_dir) / 'data' / 'live_monitoring.db'),
                    str(Path(temp_dir) / 'snapshots'),
                ],
            )


if __name__ == '__main__':
    unittest.main()
