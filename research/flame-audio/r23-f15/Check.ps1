$ErrorActionPreference='Stop'
$adb=(Get-Command adb.exe -CommandType Application).Source
$log=Join-Path $PSScriptRoot ('F15-'+(Get-Date -Format yyyyMMdd-HHmmss)+'.txt')
function Report([string]$s){Add-Content -LiteralPath $log -Value $s -Encoding UTF8; Write-Host $s}
Report "F15 read-only check $(Get-Date -Format o)"
$ids=@(& $adb devices | Where-Object {$_ -match '^\S+\s+device$'})
if ($ids.Count -ne 1) { Report 'Expected one authorized ADB device.'; exit 1 }
$id=($ids[0] -split '\s+')[0]
if ((& $adb -s $id shell getprop ro.product.vendor.device) -ne 'flame') {Report 'Not flame';exit 1}
function Snapshot([string]$cmd){
 Report ('> '+$cmd)
 $data=@(& $adb -s $id shell $cmd)
 Report ($data -join "`r`n")
}
Snapshot 'uname -a; getenforce; getprop ro.boot.slot_suffix; getprop sys.boot_completed; getprop init.svc.vendor.audio-hal; getprop init.svc.audioserver; getprop | grep flame.audio'
Snapshot 'grep flame-persist /proc/self/mountinfo; ls /dev/snd/control*; cat /sys/module/snd_soc_sm8250/parameters/flame_r9_* /sys/module/flame_audio_owner/parameters/normal_init'
Snapshot 'cat /sys/class/udc/*/maximum_speed /sys/class/udc/*/current_speed; getprop ro.vendor.hwc.drm.min_refresh_rate; settings get system peak_refresh_rate; settings get system min_refresh_rate'
Snapshot 'logcat -b all -d -t 8000 | grep -iE "FlameAudioVerify|Flame Native|FLAME-RR|Failed to init min/max|flame.audio.persist_stage|panel initialized|seamless modeset" | tail -160'
Snapshot 'dumpsys media.audio_flinger | grep -iE "writeErrors|underruns|PortVol|Standby:|Signal power|AudioStreamOut|output device|last write" | head -80'
Snapshot 'dumpsys display | grep -iE "activeMode|renderFrameRate|DesiredDisplayModeSpecs|RefreshRateRange|mAppRequestBaseMode" | head -25'
Report 'Scroll for 5 seconds now, then leave the screen still.'
foreach ($i in 1..9) {
 Snapshot 'dumpsys SurfaceFlinger --latency | head -1'
 Start-Sleep -Milliseconds 700
}
Report "Saved $log"
