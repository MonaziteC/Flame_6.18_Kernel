@echo off
setlocal
set "ANDROID_SERIAL="
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Flash.ps1" -Restore R15 %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%
