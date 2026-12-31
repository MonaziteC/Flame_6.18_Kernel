@echo off
setlocal
cd /d "%~dp0"
set "ADB=%~dp0..\adb.exe"
if not exist "%ADB%" goto fail
"%ADB%" -s FLAME618 shell getprop ro.product.vendor.device | findstr /x /c:"flame" >nul || goto fail
"%ADB%" -s FLAME618 install -r "%~dp0FlameR3.apk" || goto fail
"%ADB%" -s FLAME618 shell am start -W -n org.flame.r3/.Main || goto fail
exit /b 0
:fail
echo STOP. Check platform-tools, FLAME618 and Android unlock.
pause
exit /b 1
