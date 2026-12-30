@echo off
setlocal
cd /d "%~dp0"
set "F15_SELF=%~f0"
set "PATH=%~dp0;%~dp0..;%~dp0platform-tools;%PATH%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$s=[IO.File]::ReadAllText($env:F15_SELF); & ([ScriptBlock]::Create(($s -split '###PS_START###',3)[2]))"
pause
exit /b
###PS_START###
$ErrorActionPreference='Stop'
$dir=Split-Path -Parent $env:F15_SELF
$log=Join-Path $dir ('F15-Live-'+(Get-Date -Format yyyyMMdd-HHmmss)+'.txt')
function logline($t) { Add-Content -LiteralPath $log -Encoding UTF8 -Value $t }
function say($t){Write-Host $t;logline $t}
say "F15 live check $(Get-Date -Format o)"
$restore=$false
try {
 $adb=(Get-Command adb.exe -CommandType Application|Select-Object -First 1).Source
 $ls=@(& $adb devices|Where-Object {$_ -match '^\S+\s+device\s*$'})
 if ($ls.Count -ne 1){throw 'Connect one authorized phone.'}
 $id=($ls[0] -split '\s+')[0]
 function shell([string]$cmd){
  $p=New-Object Diagnostics.ProcessStartInfo
  $p.FileName=$adb
  $p.Arguments='-s '+$id+' shell "'+$cmd+'"'
  $p.UseShellExecute=$false
  $p.RedirectStandardOutput=$true
  $p.RedirectStandardError=$true
  $p.CreateNoWindow=$true
  $proc=[Diagnostics.Process]::Start($p)
  try{
   $o=$proc.StandardOutput.ReadToEndAsync()
   $e=$proc.StandardError.ReadToEndAsync()
   if(!$proc.WaitForExit(12000)){ $proc.Kill();return '[timeout]' }
   return ($o.Result+$e.Result).Trim()
  }finally{$proc.Dispose()}
 }
 function snap($cmd){
  logline ("--- "+(Get-Date -Format HH:mm:ss.fff)+" "+$cmd)
  $s=shell $cmd
  if(!$s){$s='[no output]'}
  logline $s
 }
 function reconnect {
  for($i=0;$i -lt 25;$i++){Start-Sleep -Seconds 1;$u=shell 'id -u';if($u -match '^\d+$'){return $u}}
  return 'offline'
 }
 if((shell 'getprop ro.product.vendor.device') -ne 'flame'){throw 'Expected Pixel 4 flame.'}
 $uid=shell 'id -u'
 say ("uid="+$uid+" kernel="+(shell 'uname -a'))
 if($uid -eq '2000'){
  Write-Host 'Optional temporary adb root gives authorized hosts root access. Trusted PC only. Do not disconnect.'
  if((Read-Host 'Type YES to enable it and restore at end, or press Enter for limited check') -ceq 'YES'){
   $restore=$true
   & $adb -s $id root
   say ('Reconnected uid='+(reconnect))
  }
 }
 snap 'getenforce; getprop ro.boot.slot_suffix; getprop sys.boot_completed; cat /proc/uptime; getprop | grep -E ''flame.audio|init.svc.(vendor.audio-hal|audioserver|vendor.flame)''; cat /dev/flame-audio-hal-owner.pid; pidof android.hardware.audio.service; pidof audioserver'
 snap 'sha256sum /vendor/bin/flame_audio_persist_check /vendor/etc/init/init.flame618.rc /vendor/etc/audio_policy_volumes.xml /vendor/lib/hw/audio.primary.msmnile.so; cat /proc/asound/cards; cat /sys/module/snd_soc_sm8250/parameters/flame_r9_* /sys/module/flame_audio_owner/parameters/normal_init; grep -H . /sys/class/remoteproc/*/name /sys/class/remoteproc/*/state'
 snap 'ls -lZ /dev/snd/control* /dev/snd/pcmC0D42c /dev/msm_audio_cal /dev/msm_cirrus_playback /mnt/vendor/persist/audio/audio.cal; for p in 1 $(pidof android.hardware.audio.service); do echo pid=$p; grep -E ''flame-persist|/mnt/vendor/persist/audio'' /proc/$p/mountinfo; done'
 $kern='dmesg | grep -iE ''flame.*(audio|normal|media|asm|cal|afe|adm|cirrus|speaker|period|rr|pcm|claim)|Panel initialized|cs35l36|nt37280|q6asm|avc:.*(audio|persist|flame)|adsp.*(error|fail)'' | tail -350'
 $alog='logcat -b main -b system -b crash -d -v threadtime | grep -iE ''FlameAudioVerify|Flame Native|audio_hw_primary.*(fail|err)|Flame-RR|failed to init min/max|seamless|flame.audio|AudioFlinger.*(err|fail)|setActiveConfig'' | tail -250'
 snap $kern
 snap $alog
 snap 'settings get system peak_refresh_rate; settings get system min_refresh_rate; settings get global low_power; getprop | grep -iE ''surface_flinger.*(refresh|idle|timer)|hwc.drm.*refresh''; cat /sys/class/udc/*/current_speed'
 $disp='dumpsys display | grep -iE ''mActiveMode|mDesiredDisplayModeSpecs|mVotesByDisplay|Vote\{|RefreshRateRange|renderFrameRate|mDisplayModeSpecs|mBrightnessZone|mRefreshRateMode|mAppRequestBaseMode'' | head -90'
 $sf='dumpsys SurfaceFlinger | grep -iE ''activeMode|active mode|refresh rate range|displaymode|seamless|refreshRateSelector|desired mode|idleTimer|touchTimer|DisplayModeId'' | head -50'
 $audio='dumpsys media.audio_flinger | grep -iE ''writeErrors|underruns|PortVol|Standby:|Signal power|AudioStreamOut|output device|last write|G dB|frames written'' | head -65'
 say 'Tap a ringtone now for 10 seconds. Low volume. No local music needed.'
 for($i=0;$i -lt 5;$i++){Start-Sleep -Seconds 2;snap $audio}
 snap 'dumpsys media.audio_policy | grep -iE ''index min|index max|AUDIO_DEVICE_OUT_SPEAKER|AUDIO_STREAM_RING|AUDIO_STREAM_ASSISTANT|volume group'' | head -70'
 say 'Open a long Settings list with Adaptive enabled. Press Enter when ready.'
 [void](Read-Host)
 snap $disp
 snap $sf
 say 'Scroll continuously for 10 seconds, then stop.'
 for($i=0;$i -lt 10;$i++){
  snap 'dumpsys SurfaceFlinger --latency | head -1; grep -h -E ''mode:|active='' /sys/kernel/debug/dri/*/state 2>/dev/null | head -4'
  if($i -eq 2){snap $disp;snap $sf}
  Start-Sleep -Milliseconds 800
 }
 say 'Stop touching the screen.'
 Start-Sleep -Seconds 3
 snap $disp
 snap $sf
 snap $kern
 snap $alog
}catch{say $_.Exception.Message}
finally{
 if($restore){
  try{& $adb -s $id unroot; $end=reconnect;say "After unroot uid=$end";if($end -ne '2000'){say 'Check connection and run adb unroot manually.'}}catch{say 'Reconnect and run adb unroot manually.'}
 }
 say "Saved $log"
}
