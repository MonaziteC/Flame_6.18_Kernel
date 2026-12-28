param([string]$Serial='FLAME618')
$ErrorActionPreference='Stop'
$env:ANDROID_SERIAL=$Serial
$adb=if(Test-Path .\adb.exe){(Resolve-Path .\adb.exe).Path}else{(Get-Command adb.exe -CommandType Application).Source}
$uid=(& $adb shell id -u).Trim()
if($LASTEXITCODE -ne 0 -or $uid -notin @('0','2000')){throw 'Unexpected ADB status'}
if((& $adb shell getprop ro.product.device).Trim() -ne 'flame'){throw 'Wrong device'}
$log=Join-Path $PWD ("Flame-R15-AOD-"+(Get-Date -Format 'yyyyMMdd-HHmmss')+".txt")
try {
 if($uid -eq '2000'){ & $adb root; & $adb wait-for-device }
 & {
  '=== identity ==='
  & $adb shell getenforce
  & $adb shell sha256sum /vendor/bin/hw/android.hardware.composer.hwc3-service.drm
  & $adb shell settings get secure doze_always_on
  '=== relevant kernel log ==='
  & $adb shell dmesg 2>&1 | Select-String 'FLAME-AOD|nt37280|DSI|dpu|drm'
  '=== display state ==='
  & $adb shell dumpsys SurfaceFlinger 2>&1 | Select-String 'DOZE|refresh|Power mode'
  '=== display HAL logs ==='
  & $adb logcat -d 2>&1 | Select-String 'FLAME-AOD|drmhwc.*(doze|power)|composer.*(doze|power)'
 } | Out-File $log -Encoding utf8
 Write-Host "Saved $log"
} finally {
 if($uid -eq '2000'){ & $adb unroot; & $adb wait-for-device }
}
