[CmdletBinding()]
param(
    [ValidateSet('Discover','Accel')][string]$Mode = 'Discover',
    [string]$Serial
)
$ErrorActionPreference='Stop'
$Here=Split-Path -Parent $MyInvocation.MyCommand.Path
$adb=Join-Path $Here 'adb.exe'
if(-not (Test-Path -LiteralPath $adb)) { $adb=Join-Path (Get-Location).Path 'adb.exe' }
if(-not (Test-Path -LiteralPath $adb)) { throw 'Keep platform-tools adb.exe in the current directory.' }
$bin=Join-Path $Here 'flame_ssc_probe'
$expected='f63bdb7d7d8e90cf6a2c2026148c887a1369a5db29f772256ff95d265de7004f'
if((Get-FileHash -LiteralPath $bin -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'Probe SHA-256 mismatch.' }
if(-not $Serial) {
    $devices=@(& $adb devices | ForEach-Object { if($_ -match '^(\S+)\s+device\s*$') { $matches[1] } })
    if($devices.Count -ne 1) { throw 'Specify -Serial using .\adb.exe devices -l (exactly one chosen authorized device).' }
    $Serial=$devices[0]
}
if($Serial -notmatch '^[A-Za-z0-9._:-]+$') { throw 'Invalid device serial.' }
$state=(& $adb -s $Serial get-state | Out-String).Trim()
if($LASTEXITCODE -ne 0 -or $state -ne 'device') { throw 'Chosen ADB device is not available.' }
$enforcing=(& $adb -s $Serial shell getenforce | Out-String).Trim()
if($LASTEXITCODE -ne 0 -or $enforcing -ne 'Enforcing') { throw 'SELinux is not confirmed Enforcing. No device change.' }
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$tag=[Guid]::NewGuid().ToString('N').Substring(0,8)
$remote="/data/local/tmp/flame-ssc-probe-$tag"
$log=Join-Path (Get-Location).Path "Flame-SSC-$Mode-$stamp.txt"
"mode=$Mode serial=$Serial enforcement=$enforcing" | Set-Content -Encoding UTF8 -LiteralPath $log
$rc=1
try{
    & $adb -s $Serial shell uname -r | Tee-Object -FilePath $log -Append
    & $adb -s $Serial shell id -u | Tee-Object -FilePath $log -Append
    & $adb -s $Serial push $bin $remote
    if($LASTEXITCODE -ne 0){throw 'Push failed.'}
    & $adb -s $Serial shell chmod 700 $remote
    if($LASTEXITCODE -ne 0){throw 'Cannot execute private temporary diagnostic.'}
    if($Mode -eq 'Accel') { $arg='--accel' } else { $arg='--discover' }
    $old=$ErrorActionPreference
    try{
      $ErrorActionPreference='Continue'
      & $adb -s $Serial shell "$remote $arg" 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath $log -Append
      $rc=$LASTEXITCODE
    } finally { $ErrorActionPreference=$old }
} finally {
    & $adb -s $Serial shell rm -f $remote | Out-Null
    $clean=$LASTEXITCODE
    "probe_exit=$rc temporary_file_remove_exit=$clean" | Tee-Object -FilePath $log -Append
    Write-Host "Log: $log"
}
if($rc -ne 0){ Write-Warning 'Probe stopped; do not force access or repeat blindly. Send the TXT log.' }
