$ErrorActionPreference = 'Stop'

$packageDir = Split-Path -Parent $PSCommandPath
$backendDir = Join-Path $packageDir 'python_backend'
$desktopDir = Join-Path $packageDir 'python_desktop'
$dataDir = Join-Path $env:LOCALAPPDATA 'Live Monitoring'
$venvDir = Join-Path $dataDir 'venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'

function Invoke-NativeCommand {
    param(
        [Parameter(Mandatory)]
        [string]$FilePath,
        [Parameter(Mandatory)]
        [string[]]$Arguments
    )

    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $FilePath @Arguments
        $script:nativeCommandExitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
}

try {
    if (-not (Test-Path -LiteralPath $backendDir -PathType Container) -or
        -not (Test-Path -LiteralPath $desktopDir -PathType Container)) {
        throw 'The installed app package is incomplete. Reinstall Live Monitoring.'
    }

    New-Item -ItemType Directory -Force -Path $dataDir,
        (Join-Path $dataDir 'ultralytics') | Out-Null
    $env:LIVE_MONITORING_DATA_DIR = $dataDir
    $env:YOLO_CONFIG_DIR = Join-Path $dataDir 'ultralytics'

    $pythonCommand = Get-Command py.exe -ErrorAction SilentlyContinue
    $pythonArguments = @('-3')
    if (-not $pythonCommand) {
        $pythonCommand = Get-Command python3.exe -ErrorAction SilentlyContinue
        if (-not $pythonCommand) {
            $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
        }
        $pythonArguments = @()
    }
    if (-not $pythonCommand) {
        throw 'Python 3.9 or later is required. Install Python from https://www.python.org/downloads/windows/ and reopen this app.'
    }

    if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
        $previousErrorActionPreference = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $pythonVersion = & $pythonCommand.Source @pythonArguments --version 2>&1
            $pythonVersionExitCode = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $previousErrorActionPreference
        }
        if ($pythonVersionExitCode -ne 0 -or
            $pythonVersion -notmatch 'Python\s+(\d+)\.(\d+)') {
            throw "Could not determine the Python version: $pythonVersion"
        }
        $pythonMajor = [int]$Matches[1]
        $pythonMinor = [int]$Matches[2]
        if ($pythonMajor -lt 3 -or
            ($pythonMajor -eq 3 -and $pythonMinor -lt 9)) {
            throw "Python 3.9 or later is required; found $pythonVersion."
        }
        Write-Host 'Creating the local Python environment...'
        Invoke-NativeCommand -FilePath $pythonCommand.Source `
            -Arguments (@($pythonArguments) + @('-m', 'venv', $venvDir))
        if ($script:nativeCommandExitCode -ne 0) {
            throw 'Could not create the Python environment.'
        }
    }

    Invoke-NativeCommand -FilePath $venvPython -Arguments @(
        '-c',
        'import cv2, fastapi, httpx, numpy, PySide6, torch, ultralytics, uvicorn, websocket; assert hasattr(cv2, "CascadeClassifier")'
    ) 2>$null
    if ($script:nativeCommandExitCode -ne 0) {
        Write-Host 'Installing the Python desktop, API, and detection dependencies. This may take several minutes...'
        Invoke-NativeCommand -FilePath $venvPython -Arguments @(
            '-m', 'pip', 'uninstall', '--yes', 'opencv-python-headless'
        )
        if ($script:nativeCommandExitCode -ne 0) {
            throw 'Could not remove the conflicting OpenCV headless package.'
        }
        Invoke-NativeCommand -FilePath $venvPython -Arguments @(
            '-m', 'pip', 'install', '--upgrade', 'pip'
        )
        if ($script:nativeCommandExitCode -ne 0) {
            throw 'Could not upgrade pip.'
        }
        Invoke-NativeCommand -FilePath $venvPython -Arguments @(
            '-m', 'pip', 'install', '-r',
            (Join-Path $backendDir 'requirements.txt')
        )
        if ($script:nativeCommandExitCode -ne 0) {
            throw 'Could not install application dependencies. Check the network connection and try again.'
        }
        Invoke-NativeCommand -FilePath $venvPython -Arguments @(
            '-c', 'import cv2; assert hasattr(cv2, "CascadeClassifier")'
        ) 2>$null
        if ($script:nativeCommandExitCode -ne 0) {
            throw 'OpenCV installed without CascadeClassifier. Reinstall the application dependencies.'
        }
    }

    Write-Host 'Starting the Python desktop application. Keep this window open while monitoring.'
    Push-Location $packageDir
    try {
        Invoke-NativeCommand -FilePath $venvPython -Arguments @(
            '-m', 'python_desktop'
        )
        if ($script:nativeCommandExitCode -ne 0) {
            throw 'The Python desktop application exited with an error.'
        }
    } finally {
        Pop-Location
    }
} catch {
    Write-Host "`nLive Monitoring could not start: $($_.Exception.Message)" -ForegroundColor Red
    Read-Host 'Press Enter to close this window'
    exit 1
}
