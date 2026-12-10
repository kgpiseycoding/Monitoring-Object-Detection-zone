@echo off
setlocal
set "ROOT_DIR=%~dp0"
cd /d "%ROOT_DIR%"
if errorlevel 1 goto :failed

if not defined APP_VERSION set "APP_VERSION=1.1.0"
set "BUILD_ENV=%ROOT_DIR%build\windows-venv"
set "PYTHON=%BUILD_ENV%\Scripts\python.exe"
set "DIST_DIR=%ROOT_DIR%build\MonitoringObjectDetection"
set "OUTPUT_DIR=%ROOT_DIR%build\installer"

if defined PYTHON_BUILD_EXE (
    "%PYTHON_BUILD_EXE%" -m venv --clear "%BUILD_ENV%"
    if errorlevel 1 goto :python_missing
) else (
    py -3.11 -m venv --clear "%BUILD_ENV%"
    if errorlevel 1 (
        python -m venv --clear "%BUILD_ENV%"
        if errorlevel 1 goto :python_missing
    )
)

"%PYTHON%" -c "import struct,sys; raise SystemExit(0 if sys.version_info[:2] == (3, 11) and struct.calcsize('P') == 8 else 1)"
if errorlevel 1 goto :python_missing

"%PYTHON%" -m pip install --upgrade pip
if errorlevel 1 goto :failed
"%PYTHON%" -m pip install -r python_backend\requirements-windows.txt -r requirements-build.txt
if errorlevel 1 goto :failed

"%PYTHON%" -m PyInstaller --noconfirm --clean --distpath "%ROOT_DIR%build" --workpath "%ROOT_DIR%build\pyinstaller" MonitoringObjectDetection.spec
if errorlevel 1 goto :failed

if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
    set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
) else (
    set "ISCC=ISCC.exe"
    where ISCC.exe >nul 2>nul
    if errorlevel 1 goto :inno_missing
)

if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"
"%ISCC%" /DAppVersion="%APP_VERSION%" /DSourceDir="%DIST_DIR%" /DOutputDir="%OUTPUT_DIR%" installer.iss
if errorlevel 1 goto :failed

echo Installer created: %OUTPUT_DIR%\MonitoringObjectDetection_Setup.exe
exit /b 0

:python_missing
echo Python 3.11 x64 is required to build the installer. Check PYTHON_BUILD_EXE or the Windows py launcher.
exit /b 1

:inno_missing
echo Inno Setup 6 is required. Install it from https://jrsoftware.org/isinfo.php.
exit /b 1

:failed
echo Windows packaging failed.
exit /b 1
