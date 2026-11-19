@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0StartMonitoring.ps1"
exit /b %ERRORLEVEL%
