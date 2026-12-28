@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0platform-tools;%~dp0kit;%~dp0;%PATH%"
set "ADB="
for /f "delims=" %%i in ('where adb.exe 2^>nul') do if not defined ADB set "ADB=%%i"
if not defined ADB (
 echo STOP - adb.exe not found.
 pause
 exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Collect-FlameUsbState.ps1" -Serial FLAME618 -Adb "%ADB%"
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" echo STOP - see the report.
pause
exit /b %rc%
