@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Build-R21.ps1"
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" echo STOP - do not flash anything.
pause
exit /b %rc%
