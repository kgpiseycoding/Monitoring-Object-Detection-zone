$ErrorActionPreference = 'Stop'

$packageDir = Split-Path -Parent $PSCommandPath
$backendDir = Join-Path $packageDir 'python_backend'
$appPath = Join-Path $packageDir 'live_monitoring.exe'
$dataDir = Join-Path $env:LOCALAPPDATA 'Live Monitoring'
$venvDir = Join-Path $dataDir 'venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'
$healthUrl = 'http://127.0.0.1:8000/health'
$apiProcess = $null
$startedApi = $false

function Test-ApiReady {
    & curl.exe --fail --silent --max-time 2 --output NUL $healthUrl 2>$null
    return $LASTEXITCODE -eq 0
}

try {
    if (-not (Test-Path -LiteralPath $backendDir -PathType Container) -or
        -not (Test-Path -LiteralPath $appPath -PathType Leaf)) {
        throw 'The installed app package is incomplete. Reinstall Live Monitoring.'
    }

    if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) {
        throw 'curl.exe is required to check the local API. Update Windows and try again.'
    }

    New-Item -ItemType Directory -Force -Path $dataDir,
        (Join-Path $dataDir 'ultralytics') | Out-Null
    $env:LIVE_MONITORING_DATA_DIR = $dataDir
    $env:YOLO_CONFIG_DIR = Join-Path $dataDir 'ultralytics'

    $envFile = Join-Path $dataDir '.env'
    if (-not (Test-Path -LiteralPath $envFile)) {
        Set-Content -LiteralPath $envFile -Encoding Ascii -Value @(
            'TELEGRAM_BOT_TOKEN=',
            'TELEGRAM_CHAT_ID='
        )
    }

    if (Test-ApiReady) {
        Write-Host 'Using the API already running at 127.0.0.1:8000.'
    } else {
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
            $pythonVersion = & $pythonCommand.Source @pythonArguments --version 2>&1
            if ($LASTEXITCODE -ne 0 -or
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
            & $pythonCommand.Source @pythonArguments -m venv $venvDir
            if ($LASTEXITCODE -ne 0) {
                throw 'Could not create the Python environment.'
            }
        }

        & $venvPython -c 'import cv2, fastapi, httpx, numpy, torch, ultralytics, uvicorn' 2>$null
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'Installing API and detection dependencies. This may take several minutes...'
            & $venvPython -m pip install --upgrade pip
            if ($LASTEXITCODE -ne 0) {
                throw 'Could not upgrade pip.'
            }
            & $venvPython -m pip install -r (Join-Path $backendDir 'requirements.txt')
            if ($LASTEXITCODE -ne 0) {
                throw 'Could not install backend dependencies. Check the network connection and try again.'
            }
        }

        Write-Host 'Starting the local API...'
        $apiProcess = Start-Process `
            -FilePath $venvPython `
            -ArgumentList '-m uvicorn main:app --host 127.0.0.1 --port 8000' `
            -WorkingDirectory $backendDir `
            -NoNewWindow `
            -PassThru
        $startedApi = $true

        $ready = $false
        for ($attempt = 0; $attempt -lt 300; $attempt++) {
            if (Test-ApiReady) {
                $ready = $true
                break
            }
            if ($apiProcess.HasExited) {
                throw "The API stopped during startup (exit code $($apiProcess.ExitCode))."
            }
            Start-Sleep -Seconds 1
        }
        if (-not $ready) {
            throw 'The API did not become ready within five minutes.'
        }
    }

    Write-Host 'API ready. Keep this window open while using the app.'
    $dashboard = Start-Process `
        -FilePath $appPath `
        -WorkingDirectory $packageDir `
        -PassThru
    $dashboard.WaitForExit()
} catch {
    Write-Host "`nLive Monitoring could not start: $($_.Exception.Message)" -ForegroundColor Red
    Read-Host 'Press Enter to close this window'
    exit 1
} finally {
    if ($startedApi -and $apiProcess -and -not $apiProcess.HasExited) {
        Stop-Process -Id $apiProcess.Id -Force
    }
}
