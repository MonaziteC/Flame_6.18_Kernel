@echo off
setlocal
where py.exe >nul 2>nul
if errorlevel 1 goto fallback
py.exe -3 "%~dp0Check-Airbrush-AfterBoot.py" %*
exit /b %errorlevel%
:fallback
python.exe "%~dp0Check-Airbrush-AfterBoot.py" %*
exit /b %errorlevel%
