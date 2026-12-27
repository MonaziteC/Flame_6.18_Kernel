# Run after a fresh B RAM boot and D enumeration. Use the existing adb root session.
$ErrorActionPreference = 'Stop'
$adb = (Resolve-Path -LiteralPath "$PSScriptRoot\adb.exe").Path
$kit = (Resolve-Path -LiteralPath "$PSScriptRoot\venus-manual.tar.gz").Path
$stage = (Resolve-Path -LiteralPath "$PSScriptRoot\stage1.sh").Path
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$prefix = Join-Path $PSScriptRoot "Venus-CVP-$stamp"
function Invoke-VenusAdb([string[]]$Arguments) {
    & $adb @Arguments | Tee-Object -FilePath "$prefix-terminal.log" -Append
    if ($LASTEXITCODE -ne 0) { throw "adb failed ($LASTEXITCODE). Do not retry on this boot." }
}
$boot = & $adb shell cat /proc/sys/kernel/random/boot_id
if ($LASTEXITCODE -ne 0 -or "$boot" -notmatch '^[0-9a-fA-F-]{36}$') { throw 'Cannot identify boot' }
$dir = "/data/local/tmp/venus-cvp-$boot"
$log = Start-Process -FilePath $adb -ArgumentList 'shell','dmesg','-w' -WindowStyle Hidden -PassThru -RedirectStandardOutput "$prefix-live.log" -RedirectStandardError "$prefix-stderr.log"
try {
    Start-Sleep -Seconds 2
    if ($log.HasExited -or (Get-Item -LiteralPath "$prefix-live.log").Length -eq 0) { throw 'No live log' }
    Invoke-VenusAdb @('shell',"mkdir $dir")
    Invoke-VenusAdb @('push',$kit,$stage,"$dir/")
    Invoke-VenusAdb @('shell',"cd $dir && tar -xzf venus-manual.tar.gz && (strings venus-core.ko | grep -q 'SM8150 CVP: CTRL_INIT=') && sh stage1.sh check")
    if ($log.HasExited) { throw 'Log stream ended before test' }
    Invoke-VenusAdb @('shell',"cd $dir && sh stage1.sh start")
} finally {
    try {
        if (-not $log.HasExited) {
            & $adb shell dmesg | Out-File -Encoding utf8 "$prefix-after.log"
        }
    } finally {
        if (-not $log.HasExited) { $log.Kill(); $log.WaitForExit() }
        Write-Host "Logs: $prefix-*.log"
    }
}
