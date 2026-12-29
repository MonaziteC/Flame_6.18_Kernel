@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0platform-tools;%~dp0kit;%~dp0;%PATH%"
echo Pixel 4 slot b - RAM boot, temporary adb root, read-only persist audio, HAL restart.
echo Use only a trusted PC. Leave USB connected until READY. No flash or automatic playback.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Sound.ps1"
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" echo STOP. Do not repeat the HAL restart in this boot.
pause
exit /b %rc%
