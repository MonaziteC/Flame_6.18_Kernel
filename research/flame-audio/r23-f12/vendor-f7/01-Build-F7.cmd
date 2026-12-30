@echo off
setlocal
cd /d "%~dp0"
set "ANDROID_SERIAL="
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Build-F7.ps1"
set "rc=%ERRORLEVEL%"
pause
exit /b %rc%
