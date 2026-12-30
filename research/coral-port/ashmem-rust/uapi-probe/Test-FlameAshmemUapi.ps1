# Scratch-only regression for the updated kernel. Run in Windows PowerShell with the two
# probe ELF files and adb.exe in the same directory (or start in platform-tools).
# No root/unroot, no reboot/flash, no device config/service change, no audio playback.
param([string]$ExpectedRelease = '')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
if (-not $here) { $here = Split-Path -Parent $MyInvocation.MyCommand.Path }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$log = Join-Path (Get-Location).Path "Flame-Ashmem-UAPI-$stamp-$PID.txt"
New-Item -Path $log -ItemType File -ErrorAction Stop | Out-Null
$serial = 'FLAME618'
$adb = Join-Path $here 'adb.exe'
if (-not (Test-Path -LiteralPath $adb -PathType Leaf)) {
    $adb = Join-Path (Get-Location).Path 'adb.exe'
}
$probeHashes = @{
    'probe-a64' = '5e9a486a275cf6c14ad41f9292b3ebb25b520177c6ca626417fdef91ca09020e'
    'probe-a32' = 'ec254e9cffc60e863e848cce772caa1455f3ebad60974237cc65a0fd97ed1bf8'
}
$scratch = ''
$final = 2
function Log([string]$Line) {
    Add-Content -LiteralPath $log -Encoding UTF8 -Value $Line
    Write-Host $Line
}
# Windows .NET Framework ProcessStartInfo does not expose ArgumentList.
# Implement quoting per Windows CRT parsing rather than forwarding through cmd.exe.
function Quote-Arg([string]$S) {
    if ($S.Length -gt 0 -and $S -notmatch '[\s"]') { return $S }
    return '"' + ([regex]::Replace([regex]::Replace($S, '(\\*)"', '$1$1\"'), '(\\+)$', '$1$1')) + '"'
}
function Run-Adb {
    param([string[]]$Words, [int]$Seconds=10, [switch]$Quiet, [switch]$EvidenceOnly)
    if ($Seconds -lt 1 -or $Seconds -gt 50) { throw 'Invalid timeout' }
    $args2 = @('-s',$serial) + $Words
    $si = New-Object System.Diagnostics.ProcessStartInfo
    $si.FileName = $adb
    $si.Arguments = (($args2 | ForEach-Object { Quote-Arg $_ }) -join ' ')
    $si.UseShellExecute = $false
    $si.CreateNoWindow = $true
    $si.RedirectStandardOutput = $true
    $si.RedirectStandardError = $true
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $si
    $timed = $false
    try {
        if (-not $p.Start()) { throw 'adb failed to start' }
        $o = $p.StandardOutput.ReadToEndAsync()
        $e = $p.StandardError.ReadToEndAsync()
        if (-not $p.WaitForExit($Seconds*1000)) {
            $timed=$true
            try { $p.Kill() } catch {}
            $null = $p.WaitForExit(1000)
        }
        $stdout = ''; $errout = ''
        if ($o.Wait(1000)) { $stdout=$o.Result.TrimEnd() }
        if ($e.Wait(1000)) { $errout=$e.Result.TrimEnd() }
        $code = 124
        if (-not $timed) { $code=$p.ExitCode }
        Log ("RUN adb -s {0} {1} exit={2} timed_out={3}" -f $serial,($Words -join ' '),$code,$timed)
        if ($EvidenceOnly) {
            # Do not copy entire app/audio dumps. Anonymous evidence only, capped.
            $lines = @(($stdout -split "\r?\n") | Where-Object {
                $_ -match '(?i)\b(?:ashmem|memfd|FMQ|FastMessageQueue|EventFlag|AidlConversion)\b|ftruncate.*Permission denied'
            } | Select-Object -Last 60)
            foreach ($l in $lines) { Log $l }
            if ($lines.Count -eq 0) { Log 'EVIDENCE no selected lines; not proof of FMQ success' }
        } elseif (-not $Quiet) {
            if ($stdout) { Log $stdout }
        }
        if ($errout) { Log $errout }
        return [pscustomobject]@{ Code=$code; Out=$stdout; ErrorText=$errout; TimedOut=$timed }
    } finally { $p.Dispose() }
}
function Require-Ok($Result,[string]$Step) {
    if ($Result.Code -ne 0) { throw "$Step failed (exit=$($Result.Code))" }
}
try {
    Log 'BEGIN ordinary shell scratch-only; no audio playback, no HAL permissions granted.'
    if (-not (Test-Path -LiteralPath $adb -PathType Leaf)) { throw 'Place adb.exe in the platform-tools directory' }
    foreach ($name in @('probe-a64','probe-a32')) {
        $file = Join-Path $here $name
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing $name" }
        $hash=(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
        Log "LOCAL $name SHA256=$hash"
        if ($hash -ne $probeHashes[$name]) { throw "SHA256 mismatch: $name" }
    }
    $r=Run-Adb @('get-state'); Require-Ok $r 'get-state'
    if ($r.Out.Trim() -ne 'device') { throw 'Target FLAME618 is not authorized and connected' }
    $r=Run-Adb @('shell','id -u'); Require-Ok $r 'id -u'
    if ($r.Out.Trim() -ne '2000') { throw 'Stop: ordinary shell UID 2000 required; this script will not change root state' }
    $r=Run-Adb @('shell','id -Z'); Require-Ok $r 'id -Z'
    if ($r.Out.Trim() -ne 'u:r:shell:s0') { throw 'Stop: standard shell SELinux domain required' }
    $r=Run-Adb @('shell','getenforce'); Require-Ok $r 'getenforce'
    if ($r.Out.Trim() -ne 'Enforcing') { throw 'Stop: SELinux must already be Enforcing' }
    $r=Run-Adb @('shell','uname -r'); Require-Ok $r 'uname'
    $release=$r.Out.Trim()
    if ($ExpectedRelease) {
        if ($release -cne $ExpectedRelease) { throw "Kernel release mismatch: expected $ExpectedRelease actual $release" }
    } else { Log 'NOTE no expected release supplied; evidence is scoped to actual uname, not a matched build assertion.' }
    foreach ($prop in @('sys.use_memfd','ro.vendor.api_level','ro.board.api_level','ro.product.first_api_level','ro.build.version.sdk')) {
        $null=Run-Adb @('shell',"getprop $prop")
    }
    $null=Run-Adb @('shell','ls -lZ /dev/ashmem*')
    $null=Run-Adb @('shell','cat /sys/fs/selinux/policy_capabilities/memfd_class')
    $r=Run-Adb @('shell','mktemp -d /data/local/tmp/flame-ashmem-probe.XXXXXXXX')
    Require-Ok $r 'mktemp'
    $candidate=$r.Out.Trim()
    if ($candidate -cnotmatch '^/data/local/tmp/flame-ashmem-probe\.[A-Za-z0-9]{8}$') {
        throw 'Unexpected scratch path. No deletion attempted.'
    }
    $scratch=$candidate
    foreach ($name in @('probe-a64','probe-a32')) {
        $r=Run-Adb @('push',(Join-Path $here $name),"$scratch/$name") -Seconds 15
        Require-Ok $r "push $name"
        $r=Run-Adb @('shell',"sha256sum $scratch/$name"); Require-Ok $r "remote hash $name"
        if (($r.Out.Trim() -split '\s+')[0].ToLowerInvariant() -ne $probeHashes[$name]) {
            throw "Remote hash mismatch: $name"
        }
        # Only this newly created scratch ELF; never chmod any existing device file.
        $r=Run-Adb @('shell',"chmod 700 $scratch/$name"); Require-Ok $r "scratch chmod $name"
    }
    $good=$true
    foreach ($abi in @('a64','a32')) {
        $other = if ($abi -eq 'a64') { 'a32' } else { 'a64' }
        $bits = if ($abi -eq 'a64') {'64'} else {'32'}
        $cmd = "timeout 40 $scratch/probe-$abi --device --peer $scratch/probe-$other --tmpfs-dir $scratch"
        $r=Run-Adb @('shell',$cmd) -Seconds 45
        $pattern = "(?m)^SUMMARY mode=ANDROID ABI=$bits pass=\d+ fail=0 blocked=0 kernel_UAPI=PASS actual_HAL_FMQ=NOT_TESTED\r?$"
        if ($r.Code -ne 0 -or $r.Out -notmatch $pattern) { $good=$false }
    }
    # No test playback or HAL calls. These are read-only observations of existing
    # system state only. A missing error line must never be counted as success.
    $null=Run-Adb @('logcat','-d','-t','1000','-s','ashmem:*','AidlConversion:*','MemoryHeapBase:*','FMQ:*','FastMessageQueue:*','audio_hw_primary:*') -Seconds 10 -EvidenceOnly
    $null=Run-Adb @('shell','dumpsys -t 5 media.audio_flinger') -Seconds 10 -EvidenceOnly
    Log 'ACTUAL_HAL_FMQ=NOT_EXERCISED; existing logs are observations, not proof of binder/FMQ or speaker output.'
    if ($good) {
        Log 'KERNEL_SCRATCH_UAPI=PASS (both ABIs, both raw/uuid node tests and cross-ABI fd transport)'
        $final=0
    } else {
        Log 'KERNEL_SCRATCH_UAPI=INCOMPLETE_OR_FAIL; inspect results, no further changes attempted.'
        $final=1
    }
} catch {
    Log ("STOP " + $_.Exception.Message)
    $final=2
} finally {
    if ($scratch) {
        try{
            $r=Run-Adb @('shell',"rm -f $scratch/probe-a64 $scratch/probe-a32 && rmdir $scratch")
            if ($r.Code -ne 0) {
                Log "Cleanup incomplete; only this scratch directory may remain: $scratch"
                if ($final -eq 0) { $final=2 }
            }
        } catch {
            Log "Cleanup error: $($_.Exception.Message); only own scratch may remain."
            if ($final -eq 0) { $final=2 }
        }
    }
    Log "END exit=$final. Send this single TXT: $log"
}
exit $final

