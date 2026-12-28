@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0platform-tools;%~dp0kit;%~dp0;%PATH%"
echo R21 CalFix - automatic low-level media and ringtone playback.
echo Unlock phone, use low nonzero media and ring volume, disconnect headphones and Bluetooth.
echo Temporary adb root and temporary FlameTone APK install on this trusted USB host.
echo Keep the phone away from ears. Press Ctrl+C now to cancel or any key to continue.
pause >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Prepare-PersistReadOnly-R21.ps1" -Serial FLAME618 -Root -PrepareReadonlyPersist
if errorlevel 1 goto fail
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Test-Auto.ps1" -Serial FLAME618 -Root -StartNormalHal -ObservePlayback -ObserveSeconds 90
if errorlevel 1 goto fail
echo Test completed.
pause
exit /b 0
:fail
echo STOP. Do not repeat this boot.
pause
exit /b 1
