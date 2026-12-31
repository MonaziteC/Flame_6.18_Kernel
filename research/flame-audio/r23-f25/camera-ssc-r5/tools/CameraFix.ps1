$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$log=Join-Path $PSScriptRoot ('Flame-R5-CameraFix-'+(Get-Date -Format yyyyMMdd-HHmmss)+'.txt')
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
Record 'Camera-only test'
try{
 $serial=Run-Adb 'get-serialno' -required
 if($serial -notmatch '^[a-zA-Z0-9_.-]+$'){throw 'Connect one authorized USB device'}
 $sel="-s $serial"
 if((Run-Adb 'shell getprop ro.product.vendor.device' -required) -ne 'flame'){throw 'Expected Pixel 4 flame'}
 Write-Host 'Camera-only follow-up. No root or firmware change.'
 Shell 'cmd media.camera watch stop'
 Shell 'getprop | grep -Ei ''vendor.flame.sensor|init.svc.vendor.sensors|ro.hardware.egl|ro.hardware.vulkan|debug.hwui.renderer'''
 $pkg='com.google.android.GoogleCamera'
 $userId=Run-Adb 'shell am get-current-user' -required
 if($userId -notmatch '^\d+$'){throw 'Cannot identify current user'}
 $installed=Run-Adb "shell pm path --user $userId $pkg"
 if($installed -notmatch 'package:'){throw 'Google Camera not found for current user. No substitute APK installed.'}
 Shell "dumpsys package $pkg | grep -E 'versionName|versionCode|android.permission.(CAMERA|RECORD_AUDIO)' | head -15"
 $act=Run-Adb "shell cmd package resolve-activity --brief --user $userId -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p $pkg"
 if($act -notmatch 'com\.google\.android\.GoogleCamera/'){throw 'No Google Camera launcher activity for this user.'}
 function Start-GCam {
  [void](Run-Adb "shell am start -W --user $userId -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p $pkg" 18)
 }
 function Camera-State {
  Shell "pidof $pkg; dumpsys -t 4 media.camera | head -350"
  Shell "dumpsys activity exit-info $pkg | head -65"
  Shell "dumpsys activity activities | grep -i GoogleCamera | head -15"
  if($watch){Shell 'cmd media.camera watch dump | tail -250'}
 }

 $trace=New-Object Diagnostics.ProcessStartInfo
 $trace.FileName=$adb
 $trace.Arguments="$sel logcat -T 1 -v threadtime -b main -b system -b events -b crash HWUI:V libEGL:V MESA:V Mesa:V EGL:V GraphicsEnvironment:V id.GoogleCamera:W CameraManagerGlobal:V CameraService:V Camera3-Device:V CameraProviderManager:V CameraDeviceClient:V DEBUG:F libc:F am_crash:I am_proc_died:I ActivityManager:I *:S"
 $trace.UseShellExecute=$false
 $trace.CreateNoWindow=$true
 $trace.RedirectStandardOutput=$true
 $trace.StandardOutputEncoding=[Text.Encoding]::UTF8
 $trace.RedirectStandardError=$true
 $proc=$null
 $watch=$false
 try {
  $proc=[Diagnostics.Process]::Start($trace)
  $stderr=$proc.StandardError.ReadToEndAsync()
  $task=$proc.StandardOutput.ReadToEndAsync()
  Shell "cmd media.camera watch start -m android.control.aeState,android.control.afState,android.sensor.timestamp -c $pkg"
  $watch=$true
  Start-GCam
  Write-Host 'Google Camera: take one rear photo, open it and return to the viewfinder. Capturing the first 12 seconds...'
  Camera-State
  Start-Sleep -Seconds 4
  Camera-State
  Start-Sleep -Seconds 8
  Camera-State
 }finally{
  if($proc){
   if(!$proc.HasExited){$proc.Kill()}
   [void]$proc.WaitForExit(2500)
   if($watch){Shell 'cmd media.camera watch stop';$watch=$false}
   if($task -and $task.Wait(3000)){
    Write-Host 'Saving the camera trace...'
    $raw=$task.Result
    $summary='No exact Google Camera native abort detected in live window. Check preview and saved photo.'
    $fatal=[regex]::Match($raw,'pid:\s*(\d+),[^\r\n]*>>> com\.google\.android\.GoogleCamera <<<')
    if($fatal.Success){
     $summary='Google Camera native failure, PID '+$fatal.Groups[1].Value
     $pattern='(?m)^\S+\s+\S+\s+'+$fatal.Groups[1].Value+'\s+\d+\s+F\s+HWUI\s*:[^\r\n]*EGL_NOT_INITIALIZED'
     if([regex]::IsMatch($raw,$pattern)){$summary+=' - HWUI EGL_NOT_INITIALIZED'}
    }
    Record $summary
    Write-Host $summary
    $keep=[regex]::Matches($raw,'(?m)^[^\r\n]*(?:GoogleCamera|CameraService|CameraProvider|Camera3-|CameraDevice|CameraManager|libEGL|HWUI|MESA|Mesa|GraphicsEnvironment|Fatal signal|Abort message|libhwui|libGLES|libEGL|gralloc)[^\r\n]*')
    $buf=New-Object System.Text.StringBuilder
    $seen=New-Object 'System.Collections.Generic.HashSet[string]'
    foreach($line in $keep){
     if($buf.Length -gt 1000000){[void]$buf.AppendLine('trace size capped');break}
     if($seen.Add($line.Value)){[void]$buf.AppendLine($line.Value)}
    }
    Record ($buf.ToString())
   }else{Record 'Live reader timeout'}
   if($stderr -and $stderr.IsCompleted){Record $stderr.Result}
   $proc.Dispose()
  }
  if($watch){Shell 'cmd media.camera watch stop'}
 }
 Record 'Camera trace complete'
 Write-Host 'Finished. No input required.'
}catch{Record $_.Exception.Message;Write-Host $_.Exception.Message}
finally{Write-Host "Log: $log"}
