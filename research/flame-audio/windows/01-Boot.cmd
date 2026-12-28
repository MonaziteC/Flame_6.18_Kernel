@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0platform-tools;%~dp0kit;%~dp0;%PATH%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0kit\Probe.ps1" -Boot
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" echo STOP - See the message above.
pause
exit /b %rc%
