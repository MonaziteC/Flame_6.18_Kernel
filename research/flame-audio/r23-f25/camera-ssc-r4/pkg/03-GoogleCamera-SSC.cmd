@echo off
setlocal
cd /d "%~dp0"
set "ANDROID_SERIAL="
set "PATH=%~dp0;%~dp0..;%~dp0..\..;%PATH%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0GoogleCamera.ps1"
pause
