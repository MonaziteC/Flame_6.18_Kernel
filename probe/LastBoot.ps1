# Windows PowerShell 5.1. Local recovery only, without root.
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$adb=Join-Path $PSScriptRoot 'adb.exe'
if (!(Test-Path $adb)) { $adb=(Get-Command adb.exe).Source }
$devices=@(& $adb devices | Where-Object { $_ -match '^\S+\s+device\s*$' })
if ($devices.Count -ne 1) { throw 'Connect one authorized Android device with USB debugging enabled.' }
$id=($devices[0] -split '\s+')[0]
if ((& $adb -s $id shell getprop ro.product.device) -notmatch '^flame\s*$') { throw 'Expected Pixel 4 (flame).' }
$log='last-boot-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.log'
$pattern='V(9|10|11|12|13|14|15|16|17|18) |FLAME-PROBE|init: |init\[1\]|avc:\s+denied|SELinux:|Fatal signal|Kernel panic|Attempted to kill init|Rebooting|watchdog bite|reboot: |CANNOT LINK|SYSTEM_LAST_KMSG|SYSTEM_RECOVERY_KMSG|SYSTEM_SERVER_WATCHDOG'
$skip='serialno|bootconfig|command line|cmdline|password|token=|androidboot\.|/data/user/|imei|imsi'
$found=0
foreach ($key in 'ro.boot.bootreason','sys.boot.reason') {
    $value=& $adb -s $id shell getprop $key
    "$key=$value" | Add-Content -Encoding UTF8 $log
}
foreach ($tag in 'SYSTEM_LAST_KMSG','SYSTEM_RECOVERY_KMSG') {
    $lines=@(& $adb -s $id shell dumpsys dropbox --print $tag | Where-Object { $_ -match $pattern -and $_ -notmatch $skip } | Select-Object -Last 260)
    if ($lines.Count) { $lines | Add-Content -Encoding UTF8 $log }
    if ($lines -match 'V(9|10|11|12|13|14|15|16|17|18) |FLAME-PROBE') { $found=1 }
}
if (!$found) { Write-Warning 'No Flame marker in accessible records. Logs may be stale, restricted or absent.' }
Write-Host "Saved $log. Review before sharing."

