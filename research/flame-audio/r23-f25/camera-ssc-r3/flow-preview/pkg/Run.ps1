$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$log=Join-Path $PSScriptRoot ('FlameFlow-'+(Get-Date -Format yyyyMMdd-HHmmss)+'.txt')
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
 Write-Host 'Installing Flame Flow. Camera permission will be granted. Keep the phone unlocked.'
 [void](Run-Adb 'install -r FlameFlow.apk' 70 -required)
 [void](Run-Adb 'shell pm grant org.flame.flow android.permission.CAMERA' -required)
 if($uid0 -eq '2000'){
  $restore=$true
  [void](Run-Adb 'root')
  [void](Run-Adb 'wait-for-device' 18)
 }
 [void](Run-Adb 'shell id -u' -required)
 Shell 'uname -r; getenforce; getprop ro.boot.slot_suffix; getprop ro.boot.flame_sensor_registry; getprop | grep -Ei ''vendor.flame.sensor|init.svc.vendor.(flame|lowi|sensors)'''
 Shell 'sha256sum /vendor/bin/flame_sensor_seed /vendor/etc/init/hw/init.sm8150.rc /vendor/bin/flame_sscrpcd /vendor/bin/flame_ssc_gate; grep -A5 vendor.lowi /vendor/etc/init/hw/init.sm8150.rc; cat /sys/class/remoteproc/remoteproc0/state'
 Shell 'ls -ldnZ /mnt/vendor/flame-persist-ro/sensors/registry /mnt/vendor/flame-persist-ro/sensors/registry/sns_reg_version /mnt/vendor/flame-sensor-stage /mnt/vendor/flame-sensor-stage/registry-candidate* /mnt/vendor/flame-sensor-stage/registry-candidate/registry /mnt/vendor/persist/sensors/registry /mnt/vendor/persist/sensors/registry/registry /dev/fastrpc-sdsp'
 Shell 'for d in /mnt/vendor/flame-persist-ro/sensors/registry/registry /mnt/vendor/flame-sensor-stage/registry-candidate/registry /mnt/vendor/persist/sensors/registry/registry; do echo $d; if test -d $d; then ls -lanZ $d | cut -d: -f1 | head -5; stat -c %u/%g/%a/%F $d/* | sort | uniq -c | head -35; fi; done'
 Shell 'dmesg | grep -Ei ''flame.sensor|flame_ssc|fastrpc|sdsp|slpi|avc:.*(sensor|camera|ssc)'' | tail -90'
 [void](Run-Adb 'shell am force-stop org.flame.flow')
 [void](Run-Adb 'shell am start -n org.flame.flow/.Main' -required)
 Write-Host 'Keep preview open. Move the phone gently for 12 seconds.'
 Start-Sleep -Seconds 12
 Shell 'dumpsys -t 5 sensorservice | grep -Ei ''total .*sensor|accel|gyro|flame.flow'' | head -40'
 Shell 'dumpsys -t 5 media.camera | grep -Ei ''org.flame.flow|frame rate|frame count|in-flight|error traces|active stream|fps|format:|size:'' | head -40'
 Shell 'logcat -b all -d -v threadtime | grep -Ei ''FlameFlow|FlameSsc|FlameSensor|flame.sensor|sscrpcd|camera.*(failed|error)|libcamera|softisp|sensor_factory'' | tail -100'
 [void](Run-Adb 'logcat -d -s FlameFlow:I')
} catch {Record $_.Exception.Message;Write-Host $_.Exception.Message}
finally{
 if($restore){
  [void](Run-Adb 'unroot')
  [void](Run-Adb 'wait-for-device' 18)
  if((Run-Adb 'shell id -u') -ne '2000'){Write-Host 'Check adb unroot manually.'}
 }
 Write-Host "Log: $log"
}
