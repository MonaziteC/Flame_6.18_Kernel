$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$log=Join-Path $PSScriptRoot ('Flame-R4-'+(Get-Date -Format yyyyMMdd-HHmmss)+'.txt')
function Record([string]$s){Add-Content -LiteralPath $log -Value $s -Encoding UTF8}
$adb=(Get-Command adb.exe -CommandType Application | Select-Object -First 1).Source
$sel='-d'
function Run-Adb([string]$cmd,[int]$seconds=12,[switch]$required){
 $i=New-Object Diagnostics.ProcessStartInfo
 $i.FileName=$adb
 $i.Arguments="$sel $cmd"
 $i.UseShellExecute=$false
 $i.RedirectStandardOutput=$true
 $i.RedirectStandardError=$true
 $i.StandardOutputEncoding=[Text.Encoding]::UTF8
 $i.StandardErrorEncoding=[Text.Encoding]::UTF8
 $p=[Diagnostics.Process]::Start($i)
 try{
  $a=$p.StandardOutput.ReadToEndAsync()
  $b=$p.StandardError.ReadToEndAsync()
  if(!$p.WaitForExit($seconds*1000)){$p.Kill();Record "TIMEOUT $cmd";if($required){throw "Timeout $cmd"};return ''}
  $out=$a.Result.Trim()
  Record ("--- "+$cmd+" exit="+$p.ExitCode+" ---")
  if($cmd -ne 'get-serialno'){Record $out}
  if($b.Result){Record $b.Result}
  if($required -and $p.ExitCode -ne 0){throw ($out+' '+$b.Result)}
  return $out
 }finally{$p.Dispose()}
}
function Shell([string]$cmd){[void](Run-Adb ('shell "'+$cmd+'"'))}
$restore=$false
try{
 $serial=Run-Adb 'get-serialno' -required
 if($serial -notmatch '^[a-zA-Z0-9_.-]+$'){throw 'Connect one authorized USB device'}
 $sel="-s $serial"
 if((Run-Adb 'shell getprop ro.product.vendor.device' -required) -ne 'flame'){throw 'Expected Pixel 4 flame'}
 $uid0=Run-Adb 'shell id -u' -required
 if($uid0 -notin @('2000','0')){throw 'Unexpected ADB user'}
 Write-Host 'Checking R4. Keep the phone unlocked. Temporary ADB root is used only to read SSC state.'
 try{
  if($uid0 -eq '2000'){
    $restore=$true
    [void](Run-Adb 'root')
    Start-Sleep -Seconds 2
    [void](Run-Adb 'wait-for-device' 20 -required)
  }
  Shell 'id -u; uname -r; getenforce; getprop ro.boot.slot_suffix; getprop | grep -Ei ''vendor.flame.sensor|init.svc.vendor.(flame|lowi|sensors)|ro.boot.flame_sensor_registry'''
  Shell 'sha256sum /vendor/bin/flame_sensor_seed /vendor/etc/init/flame-sensor-seed.rc /vendor/lib64/hw/camera.msmnile.so; cat /sys/class/remoteproc/remoteproc0/state; ls -ldnZ /dev/fastrpc-sdsp /mnt/vendor/flame-sensor-stage /mnt/vendor/flame-sensor-stage/registry-candidate* /mnt/vendor/persist/sensors/registry /mnt/vendor/persist/sensors/registry/registry'
  Shell 'for d in /mnt/vendor/flame-persist-ro/sensors/registry/registry /mnt/vendor/flame-sensor-stage/registry-candidate/registry /mnt/vendor/persist/sensors/registry/registry; do echo $d; if test -d $d; then stat -c %u/%g/%a/%F $d/* 2>/dev/null | sort | uniq -c; fi; done'
  Shell 'dmesg | grep -Ei ''flame.sensor|flame_ssc|fastrpc|sdsp|slpi|avc:.*(sensor|camera|ssc)'' | tail -70'
  Shell 'logcat -b all -d -s FlameSscReady:I FlameSensorListener:I | tail -50'
 }finally{
  if($restore){
   [void](Run-Adb 'unroot')
   Start-Sleep -Seconds 2
   [void](Run-Adb 'wait-for-device' 20)
   if((Run-Adb 'shell id -u') -ne '2000'){throw 'Could not confirm adb unroot. Run adb unroot before continuing.'}
   $restore=$false
  }
 }
 Write-Host 'Move phone gently. Measuring actual accelerometer and gyroscope events for four seconds.'
 $remote='/data/local/tmp/flame-motion-'+[guid]::NewGuid().ToString('N')
 if((Get-FileHash -LiteralPath .\motion -Algorithm SHA256).Hash -ine '45bf95373a8ae5192934ecc703c7bfa85e384382af07ae66cdda13bc608919b1'){throw 'Invalid motion binary'}
 try{
  [void](Run-Adb "push motion $remote" 15 -required)
  [void](Run-Adb "shell chmod 700 $remote" -required)
  $summary=Run-Adb "shell $remote" 10
  Write-Host $summary
 }catch{Record $_.Exception.Message;Write-Host 'Motion test failed. See log.'}
 finally{Shell "rm -f $remote"}
 Shell 'dumpsys -t 5 sensorservice | grep -Ei ''total .*sensor|accel|gyro'' | head -35'
 $pkg='com.google.android.GoogleCamera'
 $userId=Run-Adb 'shell am get-current-user' -required
 if($userId -notmatch '^\d+$'){throw 'Cannot identify current user'}
 $installed=Run-Adb "shell pm path --user $userId $pkg"
 if($installed -notmatch 'package:'){throw 'Google Camera not found for current user. No substitute APK installed.'}
 Shell "dumpsys package $pkg | grep -E 'versionName|versionCode|android.permission.(CAMERA|RECORD_AUDIO)' | head -15"
 $act=Run-Adb "shell cmd package resolve-activity --brief --user $userId -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p $pkg"
 if($act -notmatch 'com\.google\.android\.GoogleCamera/'){throw 'No Google Camera launcher activity for this user.'}
 Write-Host 'Grant CAMERA to Google Camera to avoid the broken system permission dialog.'
 [void](Run-Adb "shell pm grant --user $userId $pkg android.permission.CAMERA")
 if((Read-Host 'Optional microphone permission for Google Camera. Type MIC to grant or press Enter to skip') -ceq 'MIC'){
  [void](Run-Adb "shell pm grant --user $userId $pkg android.permission.RECORD_AUDIO")
 }
 function Start-GCam {
  [void](Run-Adb "shell am start -W --user $userId -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p $pkg" 18)
 }
 function Camera-State {
  Shell 'dumpsys -t 6 media.camera | grep -Ei ''GoogleCamera|Client Package|error traces|in-flight|frame count|fps|stream [0-9]|sensor.orientation|activeArraySize|supportedHardwareLevel'' | head -50'
  Shell 'logcat -b main -b system -b crash -d -t 1500 | grep -Ei ''GoogleCamera|Camera3-|CameraProvider|libcamera|CameraService|EGL_NOT_INITIALIZED|FlamePostProcessor|camera.msmnile'' | tail -90'
 }
 $since=Run-Adb 'shell date +%s'
 Start-GCam
 Write-Host 'Use the Google Camera rear photo mode. Take ONE photo manually and verify it opens. If it fails just press Enter.'
 Start-Sleep -Seconds 4
 Camera-State
 $result=Read-Host 'After save has finished, type OK if preview and saved photo both worked, otherwise press Enter'
 Record ('Preview and photo confirmed by tester: '+($result -ceq 'OK'))
 if($since -match '^\d{9,12}$'){
   Shell "content query --uri content://media/external/images/media --projection _id:width:height:is_pending --where 'date_added >= $since AND owner_package_name='\''$pkg'\''' | head -10"
 }
 Camera-State
 if($result -ceq 'OK'){
  [void](Run-Adb "shell am force-stop --user $userId $pkg" -required)
  Start-GCam
  Start-Sleep -Seconds 4
  Camera-State
  $again=Read-Host 'Type OK if Google Camera preview worked after reopening'
  Record ('Reopen confirmed by tester: '+($again -ceq 'OK'))
 }
}catch{Record $_.Exception.Message;Write-Host $_.Exception.Message}
finally{
 if($restore){Write-Warning 'Verify adbd status with adb shell id -u and use adb unroot if needed.'}
 Write-Host "Log: $log"
}
