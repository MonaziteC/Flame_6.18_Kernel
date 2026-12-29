@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0;%~dp0platform-tools;%PATH%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0kit\Collect.ps1"
pause
