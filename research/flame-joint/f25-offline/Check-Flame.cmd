@echo off
powershell.exe -NonInteractive -NoProfile -ExecutionPolicy Bypass -File "%~dp0Check-Flame.ps1"
set "rc=%errorlevel%"
pause
exit /b %rc%
