@echo off
setlocal
cd /d "%~dp0"
set "ANDROID_SERIAL="
set "ADB=%~dp0adb.exe"
if not exist "%ADB%" set "ADB=%~dp0..\adb.exe"
if not exist "%ADB%" set "ADB=%~dp0..\..\adb.exe"
if not exist "%ADB%" for %%I in (adb.exe) do set "ADB=%%~$PATH:I"
if not exist "%ADB%" (
 echo Extract this folder under platform-tools and try again.
 pause
 exit /b 1
)
set "L=%~dp0FlameHD-%RANDOM%.txt"
echo Flame HD 3.2 > "%L%"
"%ADB%" -d shell getprop ro.product.vendor.device > "%L%.dev" 2>&1
type "%L%.dev" >> "%L%"
findstr /x /c:"flame" "%L%.dev" >nul
if errorlevel 1 goto fail
del "%L%.dev"
echo Installing camera preview on Pixel 4 and granting CAMERA to org.flame.hd...
"%ADB%" -d install -r "%~dp0FlameHD.apk" >> "%L%" 2>&1
if errorlevel 1 goto fail
"%ADB%" -d shell pm grant org.flame.hd android.permission.CAMERA >> "%L%" 2>&1
if errorlevel 1 goto fail
"%ADB%" -d shell am force-stop org.flame.hd
"%ADB%" -d shell am start -n org.flame.hd/.Main >> "%L%" 2>&1
echo Keep phone unlocked and app visible for 10 seconds.
timeout /t 10 /nobreak >nul
"%ADB%" -d shell dumpsys -t 5 activity top | findstr /i /c:"FlameHD frames=" >> "%L%"
"%ADB%" -d shell pidof org.flame.hd >> "%L%" 2>&1
"%ADB%" -d shell getprop vendor.flame.sensor.registry_ready >> "%L%" 2>&1
"%ADB%" -d shell getprop vendor.flame.sensor.listener_registered >> "%L%" 2>&1
"%ADB%" -d logcat -d -s FlameHD:I >> "%L%" 2>&1
"%ADB%" -d logcat -b crash -d -t 400 | findstr /i /c:"org.flame.hd" /c:"EGL_NOT_INITIALIZED" /c:"camera.provider" >> "%L%"
findstr /i /c:"FlameHD" "%L%"
echo Log saved to "%L%"
pause
exit /b 0
:fail
type "%L%"
echo Check that only Pixel 4 is connected and ADB is authorized.
pause
exit /b 1
