@echo off
setlocal
cd /d "%~dp0"
set "ANDROID_SERIAL="
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Flash-F7.ps1" -Rollback
set "rc=%ERRORLEVEL%"
pause
exit /b %rc%
