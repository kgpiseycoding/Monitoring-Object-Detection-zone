from importlib.util import find_spec
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)


ROOT = Path(SPECPATH).resolve()
MODEL = ROOT / 'python_backend' / 'yolo11n.pt'
ALERT_SOUND = (
    ROOT / 'python_desktop' / 'assets' / 'sounds' / 'detection_alert.wav'
)
NOTICES = ROOT / 'THIRD_PARTY_NOTICES.txt'

for required_file in (MODEL, ALERT_SOUND, NOTICES):
    if not required_file.is_file():
        raise FileNotFoundError(
            f'Required packaged resource is missing: {required_file}'
        )

datas = [
    (str(MODEL), 'python_backend'),
    (str(ALERT_SOUND), 'python_desktop/assets/sounds'),
    (str(NOTICES), '.'),
]
datas += collect_data_files('ultralytics')
datas += collect_data_files(
    'cv2',
    includes=[
        'data/haarcascade_frontalface_alt2.xml',
        'data/haarcascade_profileface.xml',
    ],
)
binaries = (
    collect_dynamic_libs('nvidia')
    if find_spec('nvidia') is not None
    else []
)
try:
    numpy_core_exceptions = find_spec('numpy._core._exceptions')
except ModuleNotFoundError:
    numpy_core_exceptions = None
numpy_exceptions_module = (
    'numpy._core._exceptions'
    if numpy_core_exceptions is not None
    else 'numpy.core._exceptions'
)

hiddenimports = (
    collect_submodules('ultralytics')
    + collect_submodules('uvicorn')
    + [
        'cv2.data',
        'PySide6.QtMultimedia',
        'PySide6.QtMultimediaWidgets',
        numpy_exceptions_module,
    ]
)

a = Analysis(
    [str(ROOT / 'windows_app.py')],
    pathex=[str(ROOT), str(ROOT / 'python_backend')],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='MonitoringObjectDetection',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='MonitoringObjectDetection',
)
