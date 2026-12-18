# Offline local recovery through a single already-authorized USB device. Never changes settings.
[CmdletBinding()]
param([string]$BootLog)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'UsbCapture.ps1')
if (!$BootLog) {
    $item=Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'boot-v18-*.log' -File |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (!$item) { throw 'No V18 run record available for matching. Unrelated or stale boot records will not be exported.' }
    $BootLog=$item.FullName
}
$runs=@(Get-Content -LiteralPath $BootLog | Where-Object { $_ -cmatch '^FLAME18 RUN ([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})$' } |
    ForEach-Object { $_.Substring(12) } | Select-Object -Unique)
if ($runs.Count -ne 1) { throw 'Expected exactly one V18 boot ID in the input.' }
$id18=$runs[0]; $adbPath=Get-FlameAdb
if (!$adbPath) { throw 'Android platform-tools adb.exe not found.' }
$body=@'
[ "$(getprop ro.product.device)" = flame ] && [ "$(getenforce)" = Enforcing ] || exit 1
for tag in SYSTEM_LAST_KMSG SYSTEM_RECOVERY_KMSG; do
  dumpsys dropbox --print "$tag" 2>/dev/null |
    grep -oE 'V18(STATE|EVENT) run=@RUN@ t=[0-9]+ (uev=[01] apex=[01] sm=[01] sf=[01] z64=[01] z32=[01] sys=[01] anim=[01]|kind=(panic|restart) pid1=[01])' | tail -n 60
done
'@
$out=Invoke-FlameShell $adbPath ($body.Replace('@RUN@',$id18)) 12000
$rx='^V18(?:STATE run='+[regex]::Escape($id18)+' t=\d+ uev=[01] apex=[01] sm=[01] sf=[01] z64=[01] z32=[01] sys=[01] anim=[01]|EVENT run='+[regex]::Escape($id18)+' t=\d+ kind=(?:panic|restart) pid1=[01])$'
$matched=@(($out -split '\r?\n') | Where-Object { $_ -cmatch $rx } | Select-Object -Unique)
if (!$matched.Count) { Write-Warning 'No records for this boot were accessible. This does not establish a restart, panic or Android service failure.'; return }
$log=Join-Path $PSScriptRoot ('last-boot-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.log')
$matched | Out-File -Encoding UTF8 -LiteralPath $log
Write-Host "Saved $log"
