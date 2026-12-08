$ErrorActionPreference = 'Stop'

$rootDir = (Resolve-Path (Join-Path (Split-Path -Parent $PSCommandPath) '..')).Path
$buildScript = Join-Path $rootDir 'build_windows.bat'
& $buildScript
if ($LASTEXITCODE -ne 0) {
    throw 'Windows packaging failed.'
}
