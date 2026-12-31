 function Camera-State {
  Shell "pidof $pkg; dumpsys -t 6 media.camera"
  Shell "dumpsys activity exit-info $pkg | head -65"
  Shell "dumpsys activity activities | grep -i GoogleCamera | head -15"
  Shell 'cmd media.camera watch dump | tail -250'
 }
 $since=Run-Adb 'shell date +%s'
 $trace=New-Object Diagnostics.ProcessStartInfo
 $trace.FileName=$adb
 $trace.Arguments="$sel logcat -T 1 -v threadtime -b main -b system -b events -b crash"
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
   if($task -and $task.Wait(3000)){
    $lines=$task.Result -split "`n"
    Record '--- live Camera / crash / HAL timeline ---'
    $hits=$lines | Select-String -Pattern 'GoogleCamera|CameraService|CameraProvider|Camera3-|CameraDevice|CameraManager|CameraHal|Camera2|cameraserver|CamX|[Gg]cam|libcamera|FlamePostProcessor|camera\.msmnile|AndroidRuntime|FATAL EXCEPTION|Fatal signal|DEBUG\s*:|EGL_NOT_INITIALIZED|am_crash|am_anr|avc:.*camera|gralloc.*fail' -Context 0,2
    foreach($hit in $hits){Record $hit.Line;Record ($hit.Context.PostContext -join "`n")}
    Record ("Live lines="+$lines.Count)
   }else{Record 'Live reader timeout'}
   if($stderr -and $stderr.IsCompleted){Record $stderr.Result}
   $proc.Dispose()
  }
  if($watch){Shell 'cmd media.camera watch stop'}
 }
