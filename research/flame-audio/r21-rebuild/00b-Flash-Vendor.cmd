@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Flash-Vendor.ps1"
if errorlevel 1 echo STOP - check the output before proceeding.
pause
