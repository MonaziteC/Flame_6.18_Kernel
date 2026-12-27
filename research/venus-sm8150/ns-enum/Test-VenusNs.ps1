# Run once on a fresh, stable B RAM boot. Do not run D first.
$ErrorActionPreference = 'Stop'
$adb = (Resolve-Path -LiteralPath "$PSScriptRoot\adb.exe").Path
$kit = (Resolve-Path -LiteralPath "$PSScriptRoot\venus-manual.tar.gz").Path
$ns = (Resolve-Path -LiteralPath "$PSScriptRoot\Venus-NS").Path
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$prefix = Join-Path $PSScriptRoot "Venus-NS-$stamp"
function Invoke-VenusAdb([string[]]$Arguments) {
    & $adb @Arguments | Tee-Object -FilePath "$prefix-terminal.log" -Append
    if ($LASTEXITCODE -ne 0) { throw "adb exit $LASTEXITCODE. Inspect the terminal and kernel logs. Do not retry." }
}
$boot = & $adb shell cat /proc/sys/kernel/random/boot_id
if ($LASTEXITCODE -ne 0 -or "$boot" -notmatch '^[0-9a-fA-F-]{36}$') { throw 'Cannot identify boot' }
$dir = "/data/local/tmp/venus-ns-$boot"
$log = Start-Process -FilePath $adb -ArgumentList 'shell','dmesg','-w' -WindowStyle Hidden -PassThru -RedirectStandardOutput "$prefix-live.log" -RedirectStandardError "$prefix-stderr.log"
$failed = $false
try {
    Start-Sleep -Seconds 2
    if ($log.HasExited -or (Get-Item -LiteralPath "$prefix-live.log").Length -eq 0) { throw 'No live log' }
    Invoke-VenusAdb @('shell',"mkdir $dir && mkdir $dir/core $dir/enum")
    Invoke-VenusAdb @('push',"$ns\.","$dir/enum/")
    Invoke-VenusAdb @('push',$kit,"$dir/core/")
    Invoke-VenusAdb @('shell',"cd $dir/core && tar -xzf venus-manual.tar.gz && sha256sum -c SHA256SUMS && (strings venus-core.ko | grep -q 'SM8150 CVP: CTRL_INIT=') && cp ../enum/stage1.sh . && sh venus-manual.sh check 2>&1")
    Invoke-VenusAdb @('shell',"cd $dir/enum && sh enum.sh check 2>&1")
    if ($log.HasExited) { throw 'Log stream ended before enumeration' }
    Invoke-VenusAdb @('shell',"cd $dir/enum && sh enum.sh enumerate 2>&1")
    Invoke-VenusAdb @('shell',"cd $dir/core && sh stage1.sh check 2>&1")
    Write-Host 'Observe the screen and touch for 5 minutes. Press Ctrl+C to abort. Stage 1 starts automatically afterwards.'
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 10
        if ($log.HasExited) { throw 'Log stream lost' }
        if (Select-String -LiteralPath "$prefix-live.log" -Pattern 'Unhandled context fault|arm-smmu.*fault|remoteproc.*crash detected|Kernel panic|watchdog: BUG|SError Interrupt' -Quiet) { throw 'Fault in live log' }
    }
    Invoke-VenusAdb @('shell',"cd $dir/core && grep -qx $boot /proc/sys/kernel/random/boot_id && grep -qx Y /sys/module/flame_venus_enum/parameters/ns_ready && sh stage1.sh start 2>&1")
} catch {
    $failed = $true
    Write-Warning $_.Exception.Message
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
if ($failed) { exit 1 }
