# PowerShell 5.1+. R13: default read-only; optional dedicated LOCAL-ONLY DMA lifecycle check.
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial = 'FLAME618',
    [switch]$Root,
    [switch]$LocalDmaCheck,
    [switch]$MapUnmapOnly,
    [switch]$OwnerCheck
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID
$report = Join-Path $PSScriptRoot "Flame-R13-$stamp.txt"
$liveOut = Join-Path $PSScriptRoot "Flame-R13-$stamp-live.log"
$liveErr = Join-Path $PSScriptRoot "Flame-R13-$stamp-live.stderr.log"
$script:ready = $false
$script:restore = $false
$script:attempted = $false
$script:live = $null
$script:bootId = ''
$script:exitCode = 1
$script:vectorPass = $false

function Log([string]$Line) {
    Add-Content -LiteralPath $report -Value $Line -Encoding UTF8
    Write-Host $Line
}
function Mark([string]$Line) { Log ('[' + (Get-Date -Format o) + '] ' + $Line) }

# Win32 argument quoting (works on Windows PowerShell 5.1, without ArgumentList).
function Quote-Arg([string]$Value) {
    $b = New-Object System.Text.StringBuilder
    [void]$b.Append('"')
    $slashes = 0
    foreach ($ch in $Value.ToCharArray()) {
        if ($ch -eq '\') { $slashes++; continue }
        if ($ch -eq '"') { [void]$b.Append(('\' * (2 * $slashes + 1))) }
        else { [void]$b.Append(('\' * $slashes)) }
        [void]$b.Append($ch)
        $slashes = 0
    }
    [void]$b.Append(('\' * (2 * $slashes)))
    [void]$b.Append('"')
    return $b.ToString()
}
function AdbInfo([string[]]$Arguments) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $script:adb
    $info.WorkingDirectory = $PSScriptRoot
    $info.Arguments = (($Arguments | ForEach-Object { Quote-Arg $_ }) -join ' ')
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $info.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    return $info
}
function Adb([string[]]$Arguments, [int]$Seconds = 15, [switch]$Required) {
    $p = [System.Diagnostics.Process]::Start((AdbInfo $Arguments))
    try {
        $ot = $p.StandardOutput.ReadToEndAsync()
        $et = $p.StandardError.ReadToEndAsync()
        $finished = $p.WaitForExit(1000 * $Seconds)
        if (!$finished) {
            try { $p.Kill() } catch {}
            [void]$p.WaitForExit(3000)
        }
        $stdout = if ($ot.Wait(3000)) { $ot.Result } else { '[stdout drain timeout]' }
        $stderr = if ($et.Wait(3000)) { $et.Result } else { '[stderr drain timeout]' }
        $code = if ($finished) { $p.ExitCode } else { -1 }
        if ($stdout.Length) { Log ($stdout.TrimEnd()) }
        if ($stderr.Length) { Log ('STDERR:' + [Environment]::NewLine + $stderr.TrimEnd()) }
        Mark ('ADB exit={0} timeout={1}' -f $code, (!$finished))
        $value = [pscustomobject]@{Out=$stdout; Err=$stderr; Code=$code; Success=($finished -and $code -eq 0)}
        if ($Required -and !$value.Success) {
            throw "ADB exit=$code or timeout. STOP; no retry of uncertain operation."
        }
        return $value
    } finally { $p.Dispose() }
}
function Phone([string]$Label, [string]$Command, [int]$Seconds=15, [switch]$Required) {
    Mark ("BEGIN " + $Label)
    $r = Adb -Arguments @('-s',$Serial,'shell',($Command -replace '\r\n',[string][char]10)) -Seconds $Seconds -Required:$Required
    Mark ("END " + $Label)
    return $r
}
function Scalar([string]$Label,[string]$Command) {
    return (Phone -Label $Label -Command $Command -Required).Out.Trim()
}
function Same-Phone {
    $state = Adb -Arguments @('-s',$Serial,'get-state') -Required
    if ($state.Out.Trim() -cne 'device') { throw 'Selected ADB device unavailable.' }
    $device = Scalar 'device' 'getprop ro.product.device'
    $slot = Scalar 'slot' 'getprop ro.boot.slot_suffix'
    $kernel = Scalar 'kernel' 'uname -r'
    $policy = Scalar 'selinux' 'getenforce'
    $done = Scalar 'boot-completed' 'getprop sys.boot_completed'
    $id = Scalar 'boot-id' 'cat /proc/sys/kernel/random/boot_id'
    if ($device -cne 'flame' -or $slot -cne '_b' -or
        $kernel -cne '6.18.39-4k-g3dd93d5f1d92-dirty' -or
        $policy -cne 'Enforcing' -or $done -cne '1' -or
        $id -notmatch '^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$') {
        throw 'Wrong device/slot/kernel/policy/boot state; no action.'
    }
    if ($script:bootId -and $script:bootId -cne $id) { throw 'Boot ID changed; no retry.' }
    $script:bootId = $id
}
# Enumerate the actual OF compatible device, driver, group type and member.
# A missing link is not a valid group (readlink -f may succeed on missing final names).
$Q6asmProbe = @'
n=0
for link in /sys/bus/platform/devices/*; do
    [ -r "$link/of_node/compatible" ] || continue
    tr '\000' '\n' <"$link/of_node/compatible" | grep -Fxq 'qcom,q6asm-dais' || continue
    n=$((n+1))
    d=$(readlink -f "$link") || d=
    drv=
    [ ! -L "$link/driver" ] || drv=$(readlink -f "$link/driver")
    of=$(readlink -f "$link/of_node") || of=
    group=
    [ ! -L "$link/iommu_group" ] || group=$(readlink -f "$link/iommu_group")
    [ -d "$group" ] || group=
    gt=
    owner=0
    if [ -n "$group" ] && [ -r "$group/type" ]; then gt=$(cat "$group/type"); fi
    printf 'Q6ASM_DEVICE=%s\nQ6ASM_DRIVER=%s\nQ6ASM_OF=%s\nQ6ASM_GROUP=%s\nQ6ASM_GROUP_TYPE=%s\n' "$d" "$drv" "$of" "$group" "$gt"
    if [ -n "$group" ]; then
        for member in "$group"/devices/*; do
            [ -L "$member" ] || continue
            p=$(readlink -f "$member") || p=
            printf 'Q6ASM_GROUP_MEMBER=%s\n' "$p"
            [ -z "$d" ] || [ "$d" != "$p" ] || owner=1
        done
    fi
    printf 'Q6ASM_GROUP_HAS_DEVICE=%s\n' "$owner"
    spec=
    [ ! -r "$link/of_node/iommus" ] || spec=$(od -An -tx1 "$link/of_node/iommus" | tr -d '[:space:]')
    case "$spec" in
        ????????0000180100000000) printf 'Q6ASM_DT_SID_MATCH=1\n';;
        *) printf 'Q6ASM_DT_SID_MATCH=0\n';;
    esac
done
printf 'Q6ASM_MATCH_COUNT=%s\n' "$n"
'@
# This discovers the dedicated root OF calibration provider; no device-node I/O.
# DT stream identity is checked against the board data, never a runtime DMA address.
$CalProbe = @'
n=0
for link in /sys/bus/platform/devices/*; do
    [ -r "$link/of_node/compatible" ] || continue
    tr '\000' '\n' <"$link/of_node/compatible" | grep -Fxq 'google,flame-audio-calibration' || continue
    n=$((n+1))
    d=$(readlink -f "$link") || d=
    drv=
    [ ! -L "$link/driver" ] || drv=$(readlink -f "$link/driver")
    of=$(readlink -f "$link/of_node") || of=
    group=
    [ ! -L "$link/iommu_group" ] || group=$(readlink -f "$link/iommu_group")
    [ -d "$group" ] || group=
    gt=
    owner=0
    if [ -n "$group" ] && [ -r "$group/type" ]; then gt=$(cat "$group/type"); fi
    printf 'CAL_DEVICE=%s\nCAL_DRIVER=%s\nCAL_OF=%s\nCAL_GROUP=%s\nCAL_GROUP_TYPE=%s\n' "$d" "$drv" "$of" "$group" "$gt"
    if [ -n "$group" ]; then
        for member in "$group"/devices/*; do
            [ -L "$member" ] || continue
            p=$(readlink -f "$member") || p=
            printf 'CAL_GROUP_MEMBER=%s\n' "$p"
            [ -z "$d" ] || [ "$d" != "$p" ] || owner=1
        done
    fi
    printf 'CAL_GROUP_HAS_DEVICE=%s\n' "$owner"
    spec=
    [ ! -r "$link/of_node/iommus" ] || spec=$(od -An -tx1 "$link/of_node/iommus" | tr -d '[:space:]')
    case "$spec" in
        ????????00001b2100000000) printf 'CAL_DT_SID_MATCH=1\n';;
        *) printf 'CAL_DT_SID_MATCH=0\n';;
    esac
    # Compare exact OF phandles internally, emit only match state.
    apr=
    [ ! -r "$link/of_node/google,apr-core" ] || apr=$(od -An -tx1 "$link/of_node/google,apr-core" | tr -d '[:space:]')
    cores=0
    matched=0
    for a in /sys/bus/aprbus/devices/*; do
        [ -r "$a/of_node/compatible" ] || continue
        tr '\000' '\n' <"$a/of_node/compatible" | grep -Fxq 'qcom,q6core' || continue
        [ -r "$a/of_node/reg" ] || continue
        [ "$(od -An -tx1 "$a/of_node/reg" | tr -d '[:space:]')" = '00000003' ] || continue
        cores=$((cores+1))
        ph=
        [ ! -r "$a/of_node/phandle" ] || ph=$(od -An -tx1 "$a/of_node/phandle" | tr -d '[:space:]')
        if [ -n "$apr" ] && [ "$apr" = "$ph" ]; then matched=$((matched+1)); fi
    done
    printf 'CAL_APR_CORE_COUNT=%s\nCAL_APR_CORE_MATCH=%s\n' "$cores" "$matched"
done
printf 'CAL_MATCH_COUNT=%s\n' "$n"
'@

$RprocProbe = @'
for r in /sys/class/remoteproc/remoteproc*; do
    [ -r "$r/name" ] && [ -r "$r/state" ] || continue
    printf 'RPROC=%s:%s\n' "$(cat "$r/name")" "$(cat "$r/state")"
done
'@
$PowerSupplyProbe = @'
for supply in /sys/class/power_supply/*; do
    [ -d "$supply" ] || continue
    printf 'POWER_SUPPLY=%s\n' "${supply##*/}"
    for attribute in type status online present; do
        if [ -r "$supply/$attribute" ]; then
            value=$(cat "$supply/$attribute") && printf 'POWER_%s=%s\n' "$attribute" "$value"
        else
            printf 'POWER_%s=unavailable\n' "$attribute"
        fi
    done
done
'@
$PstoreProbe = @'
if ! ls /sys/fs/pstore >/dev/null; then
    printf 'PSTORE_UNAVAILABLE\n'
    exit 1
fi
n=0
rc=0
for f in /sys/fs/pstore/dmesg-ramoops* /sys/fs/pstore/console-ramoops* /sys/fs/pstore/dmesg-pstore* /sys/fs/pstore/console-pstore*; do
    [ -f "$f" ] || continue
    n=$((n+1))
    printf '\nPSTORE_FILE=%s (previous boot; not current uptime)\n' "$f"
    cat "$f" || rc=1
done
printf '\nPSTORE_KERNEL_FILE_COUNT=%s\n' "$n"
exit "$rc"
'@
function Snapshot([string]$Phase) {
    Mark "SNAPSHOT $Phase"
    $uptime = Phone "$Phase uptime" 'cat /proc/uptime'
    $group = Phone "$Phase Q6ASM IOMMU evidence" $Q6asmProbe 35
    $cal = Phone "$Phase dedicated calibration owner evidence" $CalProbe 35
    [void](Phone "$Phase deferred calibration binding (if readable)" "cat /sys/kernel/debug/devices_deferred | grep -Ei 'audio-calibration|flame-core-calibration|q6core'")
    $rproc = Phone "$Phase remoteproc" $RprocProbe
    [void](Phone "$Phase Android battery state" 'dumpsys battery' 15)
    [void](Phone "$Phase physical power supply state" $PowerSupplyProbe 15)
    $vib = Phone "$Phase vibrator service" 'getprop init.svc.vendor.vibrator.cs40l25'
    $vibHal = Phone "$Phase vibrator HAL" 'service check android.hardware.vibrator.IVibrator/default'
    $vibNode = Phone "$Phase vibrator nodes" 'ls -ld /sys/class/leds/vibrator /sys/class/leds/vibrator/activate'
    [void](Phone "$Phase vibrator status nodes" 'ls -ld /sys/class/leds/vibrator/device/fw_rev /sys/class/leds/vibrator/device/vibe_state')
    [void](Phone "$Phase ALSA cards" 'cat /proc/asound/cards')
    [void](Phone "$Phase ALSA PCM" 'cat /proc/asound/pcm')
    [void](Phone "$Phase Q6 drivers" 'ls -ld /sys/bus/aprbus/devices/*/driver /sys/bus/platform/devices/sound/driver')
    $kernelLog = Phone "$Phase available kernel ring dmesg (monotonic order)" 'dmesg' 30
    $pstore = Phone "$Phase preserved previous-boot kernel pstore" $PstoreProbe 30
    return [pscustomobject]@{Group=$group;Cal=$cal;Rproc=$rproc;Dmesg=$kernelLog;Pstore=$pstore;Uptime=$uptime;Vibrator=$vib;VibHal=$vibHal;VibNode=$vibNode}
}
function Fields([string]$Body,[string]$Key) {
    return @([regex]::Matches($Body, '(?m)^' + [regex]::Escape($Key) + '=([^\r\n]*)\r?$') |
        ForEach-Object { $_.Groups[1].Value })
}
function Require-Q6Group($GroupOut) {
    if (!$GroupOut.Success) { throw 'Q6ASM discovery failed.' }
    $g = $GroupOut.Out
    $n = @(Fields $g 'Q6ASM_MATCH_COUNT')
    $d = @(Fields $g 'Q6ASM_DEVICE')
    $drv = @(Fields $g 'Q6ASM_DRIVER')
    $group = @(Fields $g 'Q6ASM_GROUP')
    $type = @(Fields $g 'Q6ASM_GROUP_TYPE')
    $has = @(Fields $g 'Q6ASM_GROUP_HAS_DEVICE')
    $members = @(Fields $g 'Q6ASM_GROUP_MEMBER')
    $sid = @(Fields $g 'Q6ASM_DT_SID_MATCH')
    if ($n.Count -ne 1 -or $n[0] -cne '1' -or $d.Count -ne 1 -or
        $d[0] -cnotmatch '^/sys/devices/' -or $drv.Count -ne 1 -or
        $drv[0] -cnotmatch '^/sys/bus/platform/drivers/q6asm-dai$' -or
        $group.Count -ne 1 -or $group[0] -cnotmatch '^/sys/kernel/iommu_groups/[0-9]+$' -or
        $type.Count -ne 1 -or $type[0] -cnotin @('DMA','DMA-FQ') -or
        $has.Count -ne 1 -or $has[0] -cne '1' -or
        $members.Count -ne 1 -or $members[0] -cne $d[0] -or
        $sid.Count -ne 1 -or $sid[0] -cne '1') {
        throw 'Actual unique Q6ASM bound DMA domain/group membership not proven; no local DMA check attempted.'
    }
    return $group[0]
}
function Require-CalGroup($CalOut) {
    if (!$CalOut.Success) { throw 'Dedicated calibration provider discovery failed.' }
    $body = $CalOut.Out
    $n = @(Fields $body 'CAL_MATCH_COUNT')
    $d = @(Fields $body 'CAL_DEVICE')
    $drv = @(Fields $body 'CAL_DRIVER')
    $of = @(Fields $body 'CAL_OF')
    $g = @(Fields $body 'CAL_GROUP')
    $type = @(Fields $body 'CAL_GROUP_TYPE')
    $has = @(Fields $body 'CAL_GROUP_HAS_DEVICE')
    $members = @(Fields $body 'CAL_GROUP_MEMBER')
    $sid = @(Fields $body 'CAL_DT_SID_MATCH')
    $cores = @(Fields $body 'CAL_APR_CORE_COUNT')
    $corematch = @(Fields $body 'CAL_APR_CORE_MATCH')
    if ($n.Count -ne 1 -or $n[0] -cne '1' -or $d.Count -ne 1 -or
        $d[0] -cnotmatch '^/sys/devices/' -or $drv.Count -ne 1 -or
        $drv[0] -cne '/sys/bus/platform/drivers/flame-core-calibration-owner' -or
        $of.Count -ne 1 -or $of[0] -cne '/sys/firmware/devicetree/base/audio-calibration' -or
        $g.Count -ne 1 -or $g[0] -cnotmatch '^/sys/kernel/iommu_groups/[0-9]+$' -or
        $type.Count -ne 1 -or $type[0] -cnotin @('DMA','DMA-FQ') -or
        $has.Count -ne 1 -or $has[0] -cne '1' -or
        $members.Count -ne 1 -or $members[0] -cne $d[0] -or
        $sid.Count -ne 1 -or $sid[0] -cne '1' -or
        $cores.Count -ne 1 -or $cores[0] -cne '1' -or
        $corematch.Count -ne 1 -or $corematch[0] -cne '1') {
        throw 'Dedicated calibration provider is not exactly bound to its own exclusive ordinary DMA group and CORE OF identity; no local DMA test.'
    }
    return $g[0]
}
function Require-Rproc($Rp) {
    if (!$Rp.Success) { throw 'Remoteproc status unavailable.' }
    $entries = @(Fields $Rp.Out 'RPROC')
    foreach ($name in @('slpi','modem','cdsp','adsp')) {
        $rows = @($entries | Where-Object { $_ -cmatch ('^' + $name + ':') })
        if ($rows.Count -ne 1 -or $rows[0] -cne ($name + ':running')) {
            throw "Remoteproc $name not uniquely running; no local DMA check."
        }
    }
}
function Require-Vibrator($Snap) {
    if (!$Snap.Vibrator.Success -or $Snap.Vibrator.Out.Trim() -cne 'running' -or
        !$Snap.VibHal.Success -or $Snap.VibHal.Out -notmatch '(?im)^Service android\.hardware\.vibrator\.IVibrator/default: found\r?$' -or
        !$Snap.VibNode.Success) {
        throw 'Known working vibrator binding not established. No optional local DMA check.'
    }
}
function Parse-Result([string]$Text) {
    $body = $Text.Trim()
    if ($body -notmatch '^Flame AVCS R13 Result\s*:\s*(.+)$') { throw 'Missing dedicated R13 status control.' }
    $body = $Matches[1] -replace '(?i)\s*\(\s*(?:ds)?range\s+-?\d+\s*->\s*-?\d+\s*\)\s*$',''
    if ($body -cnotmatch '^13(?:[ \t]+[0-9]+){12}$') { throw 'Status is not a genuine R13 result vector.' }
    return @($body -split '\s+' | ForEach-Object { [int]$_ })
}
# The exact success contract is local-only snapshot teardown, never DSP success.
function Require-LocalTrace([string]$Live) {
    if ([string]::IsNullOrWhiteSpace($Live)) { throw 'Missing live kernel evidence.' }
    $patterns = @(
        'Flame Media R13 LOCAL-BEGIN mode=1 attempt=1(?:\s|$)',
        'Flame Media R13 V3 coverage=0xf bytes=4060(?:\s|$)',
        'Flame Media R13 LOCAL-CHECK complete; kernel snapshot released; no DSP access(?:\s|$)',
        'Flame Media R13 LOCAL-END mode=1 step=45 errno=95 flags=0xf close=0/0 gate=2(?:\s|$)'
    )
    $prev = -1
    foreach ($pattern in $patterns) {
        $hits = [regex]::Matches($Live, $pattern)
        if ($hits.Count -ne 1 -or $hits[0].Index -le $prev) {
            throw ('Missing, repeated or out-of-order local lifecycle evidence: ' + $pattern)
        }
        $prev = $hits[0].Index
    }
    if ($Live -match '(?im)Flame AVCS R13 TX-|Flame AVCS R13 REGISTER') {
        throw 'Unexpected DSP memory transport in R13 local diagnostic.'
    }
}
function Find-R13Card {
    $nodes = Phone 'enumerate actual ALSA controls' 'ls -d /dev/snd/controlC*'
    if (!$nodes.Success) { throw 'No visible ALSA controls; use read-only report.' }
    $ids = @([regex]::Matches($nodes.Out,'(?m)^/dev/snd/controlC([0-9]+)\r?$') |
        ForEach-Object { [int]$_.Groups[1].Value } | Sort-Object -Unique)
    $found = @()
    foreach ($card in $ids) {
        if ($card -lt 0 -or $card -gt 31) { throw 'Unexpected card index; STOP.' }
        $r = Phone "read result only on card $card" "tinymix -D $card 'Flame AVCS R13 Result'"
        if (!$r.Success) { continue }
        try {
            $v = @(Parse-Result $r.Out)
            $found += [pscustomobject]@{Card=$card;Status=$v}
        } catch { Mark "Ignored non-R13 result on card $card" }
    }
    if ($found.Count -ne 1) { throw 'Exactly one actual R13 card is required.' }
    return $found[0]
}
function New-LogStream([string]$Name) {
    return [System.IO.FileStream]::new($Name,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,
        [IO.FileShare]::Read,4096,[IO.FileOptions]::WriteThrough)
}
function Start-Live {
    Mark 'BEGIN dmesg -w, separate persistent chronological log'
    $lo=$null; $le=$null; $p=$null
    try {
        $lo = New-LogStream $liveOut
        $le = New-LogStream $liveErr
        $p = [System.Diagnostics.Process]::Start((AdbInfo @('-s',$Serial,'shell','dmesg -w')))
        $script:live = [pscustomobject]@{
            Process=$p; Output=$lo; Error=$le
            OutTask=$p.StandardOutput.BaseStream.CopyToAsync($lo)
            ErrTask=$p.StandardError.BaseStream.CopyToAsync($le)
        }
        for ($i=0; $i -lt 10; $i++) {
            Start-Sleep -Milliseconds 500
            if ($p.HasExited) { throw 'Live dmesg exited before trigger; no local DMA check.' }
            if ((Get-Item -LiteralPath $liveOut).Length -gt 0) { return }
        }
        throw 'Live dmesg produced no evidence; no local DMA check.'
    } catch {
        if (!$script:live) {
            if ($p) { try { $p.Kill() } catch {}; $p.Dispose() }
            if ($lo) { $lo.Dispose() }
            if ($le) { $le.Dispose() }
        }
        throw
    }
}
function Stop-Live {
    if (!$script:live) { return }
    $p = $script:live.Process
    try {
        # Kill the local ADB reader only, never a device process/service.
        if (!$p.HasExited) { $p.Kill(); [void]$p.WaitForExit(3000) }
        [void]$script:live.OutTask.Wait(3000)
        [void]$script:live.ErrTask.Wait(3000)
    } catch { Mark ('LIVE capture ended: ' + $_.Exception.Message) }
    finally {
        $script:live.Output.Dispose()
        $script:live.Error.Dispose()
        $p.Dispose()
        $script:live = $null
        Mark 'END live dmesg; local log retained'
        if (Test-Path -LiteralPath $liveOut) {
            Add-Content -LiteralPath $report -Encoding UTF8 -Value ('=== LIVE DMESG (original kernel order) ===' +
                [Environment]::NewLine + [IO.File]::ReadAllText($liveOut))
        }
        if (Test-Path -LiteralPath $liveErr) {
            Log ('=== LIVE READER STDERR ===' + [Environment]::NewLine + [IO.File]::ReadAllText($liveErr))
        }
    }
}

try {
    if ($MapUnmapOnly -or $OwnerCheck) { throw 'R12/AVCS MAP and old owner trigger disabled. Only the R13 local DMA lifecycle is available via -LocalDmaCheck.' }
    Mark "Pixel 4 / R13 read-only diagnostic (default) / target=$Serial"
    if (Test-Path -LiteralPath '.\adb.exe' -PathType Leaf) {
        $script:adb = (Resolve-Path -LiteralPath '.\adb.exe').Path
    } else {
        $script:adb = (Get-Command adb.exe -CommandType Application -ErrorAction Stop).Source
    }
    $devices = Adb -Arguments @('devices','-l') -Required
    $rows = @($devices.Out -split '\r?\n' | Where-Object {
        $_ -cmatch ('^' + [regex]::Escape($Serial) + '\s')
    })
    if ($rows.Count -ne 1 -or $rows[0] -cnotmatch ('^' + [regex]::Escape($Serial) + '\s+device(?:\s|$)')) {
        throw 'Selected serial is not one authorized device. No action.'
    }
    Same-Phone
    $script:ready = $true
    $uid = Scalar 'ADB identity' 'id -u'
    if ($Root -and $uid -eq '2000') {
        $script:restore = $true
        Mark 'Temporary ADB root explicitly requested'
        [void](Adb -Arguments @('-s',$Serial,'root') -Seconds 20 -Required)
        [void](Adb -Arguments @('-s',$Serial,'wait-for-device') -Seconds 25 -Required)
        Same-Phone
        $uid = Scalar 'after root' 'id -u'
        if ($uid -ne '0') { throw 'Temporary root not available. No transaction.' }
    }
    $before = Snapshot 'BEFORE'
    if (!$LocalDmaCheck) {
        try { [void](Find-R13Card) } catch { Mark ('Dedicated R13 read-only status unavailable: ' + $_.Exception.Message) }
        Mark 'READ_ONLY_COMPLETE; no control write or DMA operation. Unavailable evidence is not success.'
        $script:exitCode = 0
    } else {
        Mark 'Explicit R13 local DMA-BUF lifecycle (no DSP access)'
        $grp = Require-Q6Group $before.Group
        $calGrp = Require-CalGroup $before.Cal
        if ($calGrp -ceq $grp) { throw 'Calibration owner must not reuse the ASM DMA group.' }
        Require-Rproc $before.Rproc
        Require-Vibrator $before
        if (!$before.Pstore.Success) { throw 'pstore unavailable; no local DMA check.' }
        if (!$before.Dmesg.Success -or [string]::IsNullOrWhiteSpace($before.Dmesg.Out)) {
            throw 'Kernel dmesg inaccessible; no local DMA check.'
        }
        if ($before.Dmesg.Out -match '(?im)(Unhandled context fault|context fault|translation fault|permission fault|arm-smmu[^\r\n]*global fault)') {
            throw 'Current-boot kernel fault already present. Inspect BEFORE logs; no local DMA check.'
        }
        $target = Find-R13Card
        $v = $target.Status
        if (($v -join ' ') -cne '13 0 0 0 0 0 0 0 0 0 0 0 0') {
            throw 'R13 result not pristine; no repeat.'
        }
        $marker = Join-Path $PSScriptRoot "Flame-R13-$($script:bootId).attempt"
        if (Test-Path -LiteralPath $marker) { throw 'This boot already has an attempt record; no repeat.' }
        Start-Live
        Same-Phone
        Require-Rproc (Phone 'pre-trigger remoteproc' $RprocProbe)
        $current = Require-Q6Group (Phone 'pre-trigger Q6ASM IOMMU' $Q6asmProbe 35)
        if ($current -cne $grp) { throw 'Q6ASM IOMMU group changed; STOP.' }
        $currentCal = Require-CalGroup (Phone 'pre-trigger dedicated calibration owner' $CalProbe 35)
        if ($currentCal -cne $calGrp -or $currentCal -ceq $current) { throw 'Calibration provider changed or shares ASM group; STOP.' }
        $card = $target.Card
        $check = Phone 'final dedicated R13 pre-trigger vector' "tinymix -D $card 'Flame AVCS R13 Result'" -Required
        $latest = @(Parse-Result $check.Out)
        if (($latest -join ' ') -cne ($v -join ' ')) { throw 'Result changed during preflight; no write.' }
        if ($script:live.Process.HasExited) { throw 'Live recorder exited; no local DMA check.' }
        # Host marker creation is atomic. Keep even after timeout/disconnect.
        $markFile = [IO.File]::Open($marker,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
        $markFile.Dispose()
        $script:attempted = $true
        Mark "ONE SHOT R13 PRIVATE LOCAL CHECK, card=$card cal-group=$calGrp"
        # Only diagnostic trigger. Kernel may allocate, attach/map/unmap and release a private local snapshot; no DSP access or REGISTER.
        # Never touch R11 Media Command or Instance ID.
        $reply = Phone 'R13 local DMA-only command' "tinymix -D $card 'Flame AVCS R13 Command' 1" 55
        $result = Phone 'R13 read final result' "tinymix -D $card 'Flame AVCS R13 Result'" 15 -Required
        $a = @(Parse-Result $result.Out)
        # EOPNOTSUPP is intentional; tinymix may exit nonzero. Timeout never counts.
        if ($reply.Code -eq -1 -or ($a -join ' ') -cne '13 1 1 45 95 16 15 0 0 2 2 0 1') {
            throw 'R13 local diagnostic did not reach exact stage45 release/stop vector. Preserve actual stage/errno; STOP; no repeat.'
        }
        Same-Phone
        Require-Rproc (Phone 'post-trigger remoteproc' $RprocProbe)
        $after = Snapshot 'AFTER'
        $current = Require-Q6Group $after.Group
        $currentCal = Require-CalGroup $after.Cal
        if ($currentCal -cne $calGrp -or $currentCal -ceq $current) { throw 'Post-test provider changed/shares ASM group; STOP.' }
        Require-Rproc $after.Rproc
        Require-Vibrator $after
        if ($current -cne $grp -or !$after.Dmesg.Success -or !$after.Pstore.Success) {
            throw 'Post-transaction group/dmesg unavailable or changed; inspect logs.'
        }
        if ($after.Dmesg.Out -match '(?im)(Unhandled context fault|context fault|translation fault|permission fault|arm-smmu[^\r\n]*global fault)') {
            throw 'Current-boot kernel fault observed; no repeat.'
        }
        Mark 'Exact R13 local release/STOP vector received; validating live trace.'
        $script:vectorPass = $true
        $script:exitCode = 2
    }
} catch {
    Mark ('STOP ' + $_.Exception.Message)
    if ($script:attempted) { Mark 'Attempt recorded. Do not retry on this boot, including after host timeout.' }
} finally {
    if ($script:ready -and $script:exitCode -eq 1) {
        try {
            [void](Phone 'FINAL boot-id' 'cat /proc/sys/kernel/random/boot_id')
            [void](Snapshot 'FINAL_EVIDENCE')
        } catch { Mark ('FINAL evidence incomplete: ' + $_.Exception.Message) }
    }
    try { Stop-Live } catch { Mark ('Failed to finish live log: ' + $_.Exception.Message); $script:exitCode = 1 }
    if ($script:vectorPass) {
        try {
            $live = if (Test-Path -LiteralPath $liveOut -PathType Leaf) { [IO.File]::ReadAllText($liveOut) } else { '' }
            Require-LocalTrace $live
            if ($live -match '(?im)(audit_lost=|Skipping entries from slow reader)') {
                Mark 'Kernel ring/audit/Android logging can lose older records. The local diagnostic window is verified, not a complete boot transcript.'
            }
            if ($script:exitCode -eq 2) {
                Mark 'EXPECTED STOP step45 EOPNOTSUPP. V3 coverage/local DMA-BUF release trace verified. No DSP MAP/REGISTER/readout; not audio success.'
            }
        } catch {
            $script:exitCode = 1
            Mark ('STOP trace incomplete or unexpected: ' + $_.Exception.Message)
        }
    }
    if ($script:restore) {
        try {
            if ((Scalar 'restore-device' 'getprop ro.product.device') -cne 'flame') { throw 'Device changed.' }
            [void](Adb -Arguments @('-s',$Serial,'unroot') -Seconds 20 -Required)
            [void](Adb -Arguments @('-s',$Serial,'wait-for-device') -Seconds 25 -Required)
            if ((Scalar 'restored UID' 'id -u') -ne '2000') { throw 'UID not restored.' }
            Mark 'ADB restored uid=2000'
        } catch {
            $script:exitCode = 1
            Mark ('ADB root restore unconfirmed. Use .\adb.exe -s ' + $Serial + ' unroot on the trusted host.')
        }
    }
    Write-Host ('Return this private report: ' + $report)
    if (Test-Path -LiteralPath $liveOut) { Write-Host ('Live log: ' + $liveOut) }
}
exit $script:exitCode



