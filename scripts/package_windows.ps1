$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $PSCommandPath
$rootDir = (Resolve-Path (Join-Path $scriptDir '..')).Path
$flutterDir = Join-Path $rootDir 'flutter_app'
$buildDir = Join-Path $flutterDir 'build'
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$packageRoot = Join-Path $buildDir "windows-package-$timestamp"
$packageDir = Join-Path $packageRoot 'Live Monitoring'
$backendPackageDir = Join-Path $packageDir 'python_backend'
$appBuildDir = Join-Path $buildDir 'windows\x64\runner\Release'
$outputDir = Join-Path $buildDir 'installers'
$installerScript = Join-Path $scriptDir 'windows\installer.iss'

Push-Location $flutterDir
try {
    flutter build windows --release
    if ($LASTEXITCODE -ne 0) {
        throw 'Flutter Windows release build failed.'
    }
} finally {
    Pop-Location
}

$appExecutable = Join-Path $appBuildDir 'live_monitoring.exe'
if (-not (Test-Path -LiteralPath $appExecutable -PathType Leaf)) {
    throw "Flutter output was not found at $appExecutable."
}

New-Item -ItemType Directory -Force -Path $packageDir, $backendPackageDir, $outputDir | Out-Null
Get-ChildItem -LiteralPath $appBuildDir -Force |
    Copy-Item -Destination $packageDir -Recurse -Force

$backendSourceDir = Join-Path $rootDir 'python_backend'
$runtimeDirectories = @(
    'api',
    'camera',
    'config',
    'database',
    'detection',
    'events',
    'notifications',
    'tracking',
    'zones'
)
foreach ($directory in $runtimeDirectories) {
    $source = Join-Path $backendSourceDir $directory
    if (-not (Test-Path -LiteralPath $source -PathType Container)) {
        throw "Required backend directory is missing: $source"
    }
    $destination = Join-Path $backendPackageDir $directory
    New-Item -ItemType Directory -Force -Path $destination | Out-Null
    Get-ChildItem -LiteralPath $source -Force |
        Copy-Item -Destination $destination -Recurse -Force
}

$runtimeFiles = @(
    '__init__.py',
    'app_settings.py',
    'main.py',
    'requirements.txt',
    'yolo11n.pt',
    '.env.example'
)
foreach ($file in $runtimeFiles) {
    $source = Join-Path $backendSourceDir $file
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
        throw "Required backend file is missing: $source"
    }
    Copy-Item -LiteralPath $source -Destination $backendPackageDir
}

Copy-Item -LiteralPath (Join-Path $scriptDir 'windows\StartMonitoring.ps1') `
    -Destination $packageDir
Copy-Item -LiteralPath (Join-Path $scriptDir 'windows\Start Live Monitoring.bat') `
    -Destination $packageDir
Copy-Item -LiteralPath (Join-Path $scriptDir 'windows\INSTALL.txt') `
    -Destination $packageDir

$innoCompiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($innoCompiler) {
    $innoPath = $innoCompiler.Source
} else {
    $innoPath = Join-Path `
        ([Environment]::GetFolderPath('ProgramFilesX86')) `
        'Inno Setup 6\ISCC.exe'
}
if (-not (Test-Path -LiteralPath $innoPath -PathType Leaf)) {
    throw 'Inno Setup 6 is required. Install it from https://jrsoftware.org/isinfo.php.'
}

$versionLine = Select-String `
    -Path (Join-Path $flutterDir 'pubspec.yaml') `
    -Pattern '^version:\s*"?(\d+\.\d+\.\d+)'
if (-not $versionLine) {
    throw 'Could not read the app version from flutter_app/pubspec.yaml.'
}
$appVersion = $versionLine.Matches[0].Groups[1].Value
$outputBaseName = "LiveMonitoring-Windows-Setup-$timestamp"

& $innoPath `
    "/DSourceDir=$packageDir" `
    "/DOutputDir=$outputDir" `
    "/DOutputBaseName=$outputBaseName" `
    "/DAppVersion=$appVersion" `
    $installerScript
if ($LASTEXITCODE -ne 0) {
    throw 'Inno Setup failed to create the Windows installer.'
}

Write-Host "Created $(Join-Path $outputDir "$outputBaseName.exe")"
