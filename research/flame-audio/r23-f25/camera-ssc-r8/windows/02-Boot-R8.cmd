@echo off
setlocal
cd /d "%~dp0"
set "ANDROID_SERIAL="
set "PATH=%~dp0platform-tools;%~dp0kit;%~dp0;%~dp0..;%PATH%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\Flame-R7\kit\Probe.ps1" -Boot
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%
