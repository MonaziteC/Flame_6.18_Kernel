@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0platform-tools;%~dp0kit;%~dp0;%PATH%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Test-R21-Manual.ps1" -Serial FLAME618 -Root -StartNormalHal -ObservePlayback -ObserveSeconds 90
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" echo STOP - see the report.
pause
exit /b %rc%
