@echo off
setlocal
cd /d "%~dp0"
set "ANDROID_SERIAL="
set "PATH=%~dp0;%~dp0..;%~dp0..\..;%PATH%"
where py.exe >nul 2>nul
if errorlevel 1 goto python
py -3 "%~dp0collect_r7.py" %*
exit /b %errorlevel%
:python
where python.exe >nul 2>nul
if errorlevel 1 goto missing
python "%~dp0collect_r7.py" %*
exit /b %errorlevel%
:missing
echo Python 3.8+ is needed. No check was run. No files on the phone were changed.
exit /b 3
