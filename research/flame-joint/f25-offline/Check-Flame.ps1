# Read-only. No root transition, writes, reboot, module insertion or partition access.
$ErrorActionPreference='Stop'
$adb=$null
foreach($p in @((Join-Path $PSScriptRoot 'adb.exe'),(Join-Path (Split-Path $PSScriptRoot -Parent) 'adb.exe'))){
  if(Test-Path -LiteralPath $p -PathType Leaf){$adb=$p; break}
}
if(!$adb){$adb=(Get-Command adb -CommandType Application -ErrorAction Stop).Source}
function Query([string]$Command){
  $lines=& $adb -s $script:serial shell $Command
  if($LASTEXITCODE -ne 0){throw "ADB query failed: $Command"}
  return (($lines -join ' ').Trim())
}
$devices=@(& $adb devices | Where-Object {$_ -match '^\S+\s+device\s*$'})
if($LASTEXITCODE -ne 0 -or $devices.Count -ne 1){throw 'Connect exactly one authorized device.'}
$script:serial=($devices[0] -split '\s+')[0]
if((Query 'getprop ro.product.device') -cne 'flame'){throw 'Not Pixel 4 flame. Stopping.'}
if((Query 'getprop sys.boot_completed') -ne '1'){throw 'Wait for Android to finish booting.'}
$boot=Query 'cat /proc/sys/kernel/random/boot_id'
if($boot -notmatch '^[0-9a-f-]{36}$'){throw 'Boot identity unavailable.'}
$probe=Query 'sha256sum /vendor/bin/flame_c2_probe 2>/dev/null || echo unavailable'
$kind=switch (($probe -split '\s+')[0]){
 '037085f4bd9ba9de8249b8c6e9093a8242c8015010a060e611ebe200146ffe33' {'R11'}
 '633c8df48e1f252a29c977a8387cba90878456e980176c2d04c76e0bebc35c66' {'R12 original reference'}
 'unavailable' {'unavailable'}
 default {'unrecognized'}
}
$r=[ordered]@{
 scope='Read-only inventory. No decode, power or DMA test.'
 kernel=(Query 'uname -r')
 slot=(Query 'getprop ro.boot.slot_suffix')
 selinux=(Query 'getenforce')
 codec2_probe=$kind
 venus=(Query 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status 2>/dev/null || echo unavailable')
 abc_id_interface=(Query 'if [ -e /sys/bus/pci/drivers/flame_abc/identify ]; then echo present; else echo unavailable; fi')
 abc_cached_result=(Query 'cat /sys/bus/pci/drivers/flame_abc/pmic_result 2>/dev/null || echo unavailable')
 pci_vendor=(Query 'cat /sys/bus/pci/devices/0001:01:00.0/vendor 2>/dev/null || echo unavailable')
 pci_device=(Query 'cat /sys/bus/pci/devices/0001:01:00.0/device 2>/dev/null || echo unavailable')
}
if((Query 'cat /proc/sys/kernel/random/boot_id') -cne $boot){throw 'Phone rebooted. Discarding mixed results.'}
$path=Join-Path $PSScriptRoot ('Flame-Check-'+(Get-Date -Format yyyyMMdd-HHmmss-fff)+'.json')
$json=$r|ConvertTo-Json
$json|Set-Content -LiteralPath $path -Encoding UTF8
Write-Host $json
Write-Host "Saved $path"
