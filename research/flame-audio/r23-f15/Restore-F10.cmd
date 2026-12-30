@echo off
setlocal
cd /d "%~dp0"
set "ANDROID_SERIAL="
set "PATH=%~dp0;%~dp0platform-tools;%~dp0..;%PATH%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Flash.ps1" -Rollback
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
