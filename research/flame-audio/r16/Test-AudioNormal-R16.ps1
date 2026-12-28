# R16 normal protected audio: default read-only observer; explicit one-shot HAL init only.
# No diagnostic controls, mixer writes, PCM triggers, mute or unmute.
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial='FLAME618',
    [switch]$Root,
    [ValidateRange(10,180)][int]$ObserveSeconds=60,
    [switch]$ObservePlayback,
    [switch]$StartNormalHal
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$stamp=(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+$PID
$report=Join-Path $PSScriptRoot "Flame-R16-NormalAudio-$stamp.txt"
$liveOut=Join-Path $PSScriptRoot "Flame-R16-NormalAudio-$stamp-live.log"
$liveErr=Join-Path $PSScriptRoot "Flame-R16-NormalAudio-$stamp-live.stderr.log"
$script:bootId=''
$script:restore=$false
$script:live=$null
$script:exitCode=1
$script:attempted=$false
$script:armOffset=-1
$script:halStarted=$false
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
$AudioEndpointProbe = @'
for node in /dev/msm_audio_cal /dev/msm_cirrus_playback /dev/ion /dev/dma_heap/system /dev/dma_heap/system-uncached /dev/snd/controlC*; do
    if [ -e "$node" ]; then
        ls -ldZ "$node"
    else
        printf 'AUDIO_NODE_ABSENT=%s\n' "$node"
    fi
done
'@
$AudioHalProbe = @'
printf '=== actual audio processes ===\n'
ps -AZ | grep -E 'android[.]hardware[.]audio[.]service|android[.]hardware[.]bluetooth[.]audio|audioserver' || true
printf '=== registered audio services ===\n'
service list | grep -E 'android[.]hardware[.]audio[.]|android[.]hardware[.]soundtrigger|media[.]audio_(flinger|policy)' || true
'@

# Only actual, known non-payload log markers are copied into shareable report.
# No raw calibration values, PCM data, packets, DMA addresses, or complete
# dmesg/logcat dumps are emitted by this script.
$SafeKernelObserver = @'
awk '
function stamp(line) {
    if (match(line,/^\[[[:space:]0-9.]+\]/)) return substr(line,RSTART,RLENGTH)
    return ""
}
BEGIN { print "SAFE_KERNEL_FILTER_ACTIVE"; fflush() }
{
    # Never count a previous boot echoed from ramoops as current evidence.
    if (index($0,"V18 PS[") || index($0,"V18 pstore file=")) next
    if (match($0, /(Flame normal cal open phase=(credential|mode|provider) ret=-?[0-9]+|Flame normal cal ioctl phase=(credential|command|length|copy) ret=-?[0-9]+|Flame normal cal request op=(200|201|203) type=-?[0-9]+ size=(32|36|40|44|48|52) extent=-?[0-9]+ phase=(decode|session|support|fallback|borrow|ledger-register|ledger-claim|owner-adopt|owner-revalidate|owner-set|ledger-is-claimed|ledger-release|owner-dealloc|unsupported) ret=-?[0-9]+|FL20DEV 6 25 [0-9]+|FLAME-ION: alloc failed mask=0x[0-9a-fA-F]+ flags=0x[0-9a-fA-F]+ len=[0-9]+ rc=-?[0-9]+|Flame normal HAL deferred; no remote registration|Flame normal HAL postboot armed; no DSP command sent|Flame normal HAL postboot attempt consumed|Flame normal HAL postboot original source metadata ret=-?[0-9]+|Flame normal HAL type39 V3 step=[0-9]+ ret=-?[0-9]+ stage=[0-9]+|Flame AVCS R14 (MAP|REGISTER|UNMAP) ACK|Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback|Flame AVCS R14 STOP step=[0-9]+ ret=-?[0-9]+; no retry or guessed cleanup|Flame AVCS READY query ret=-?[0-9]+ state=0x[0-9a-fA-F]+|Flame normal per-unit original Cirrus source accepted|Flame normal media source app=(69936|69940) type=[0-9]+ captured mask=0x[0-9a-fA-F]+|Flame normal AFE (RX|TX) source verified|Flame normal AFE (RX|TX) topology\/common ACK|Flame AFE protected (TX|RX) group (CFG|ON|OFF) ACK|Flame AFE protected (TX|RX) (START|STOP) ACK|Flame normal Cirrus paired config\/usecase ACK|Flame normal stock VI report flags\/R\/Z matches accepted source|Flame normal protected playback health verified|Flame AFE normal RX BE adopted existing START ACK; no new START|Flame AFE normal RX BE released borrow; no STOP|Flame normal ASM OPEN\/FORMAT\/PP ACK fe=[0-9]+ session=[0-9]+ app=(69936|69940)|Flame normal ADM OPEN\/MATRIX\/PP ACK fe=[0-9]+ session=[0-9]+ app=(69936|69940)|Flame protected paired amp unmute readback PASS|Flame protected paired amp close readback PASS|Flame protected paired amp (open|health) failed=-?[0-9]+ close=-?[0-9]+\/-?[0-9]+|Flame protected paired amp close failed=-?[0-9]+|Flame VI normal output closure failed: -?[0-9]+|Flame physical output closure failed: -?[0-9]+|Flame protection latched; output kept off [(]IRQ I\/O -?[0-9]+[)])$/)) {
        message=substr($0,RSTART,RLENGTH)
        print stamp($0) " " message; fflush(); next
    }
    if ($0 ~ /Unhandled context fault|context fault|translation fault|permission fault|arm-smmu.*global fault/) {
        print stamp($0) " KERNEL_IOMMU_FAULT_OBSERVED (payload omitted)"; fflush(); next
    }
    if ($0 ~ /Kernel panic|Oops:|BUG: unable to handle kernel/) {
        print stamp($0) " KERNEL_FATAL_OBSERVED (payload omitted)"; fflush()
    }
}'
'@
$PcmProbe = @'
# Actual PCM42 device registration is distinct from substream proc visibility.
reg=UNKNOWN
if [ -r /proc/asound/pcm ]; then
    count=$(grep -Ec '^[0-9]+-42:[[:space:]]+Flame VI Hostless .*capture [1-9][0-9]*' /proc/asound/pcm 2>/dev/null)
    case "$count" in 1) reg=PRESENT;; 0) reg=NOT_LISTED;; *) reg=AMBIGUOUS;; esac
fi
printf 'PCM42_CAPTURE_REGISTRATION=%s\n' "$reg"
n42=0; readable42=0
for dir in /proc/asound/card*/pcm42c/sub* /proc/asound/card*/pcm*p/sub*; do
    [ -d "$dir" ] || continue
    case "$dir" in */pcm42c/sub*) n42=$((n42+1));; esac
    printf 'PCM_PATH=%s\n' "$dir"
    if [ -r "$dir/status" ]; then
        if awk '/^(state|hw_ptr|appl_ptr)[[:space:]]*:/ { print }' "$dir/status" 2>/dev/null; then
            case "$dir" in */pcm42c/sub*) readable42=$((readable42+1));; esac
        fi
        grep -Ex 'closed|disconnected' "$dir/status" 2>/dev/null || true
    else
        printf 'PCM_STATUS=unavailable\n'
    fi
    if [ -r "$dir/hw_params" ]; then
        awk '/^(access|format|channels|rate|period_size|buffer_size)[[:space:]]*:/ { print }' "$dir/hw_params"
    fi
done
printf 'PCM42_CAPTURE_VISIBLE_SUBSTREAMS=%s\nPCM42_CAPTURE_READABLE_STATUS=%s\n' "$n42" "$readable42"
if [ "$readable42" = 0 ]; then
    printf 'PCM42_CAPTURE_ACTIVITY=UNKNOWN (no readable substream status; registration independently reported)\n'
else
    printf 'PCM42_CAPTURE_ACTIVITY=OBSERVABLE (inspect actual state/counters above)\n'
fi
'@
$SafeHalObserver = @'
# Only classified ACDB/audio HAL errors, no complete log messages or payloads.
awk '
function stamp(line) {
    if (match(line,/^[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9][.][0-9]+/)) return substr(line,RSTART,RLENGTH)
    return ""
}
BEGIN { print "SAFE_HAL_ERROR_FILTER_ACTIVE"; fflush() }
{
    s=tolower($0);
    failed=(s ~ /fail|error|denied|unable|invalid|unsupported|not found|no such/);
    if (s ~ /ion_alloc_fd/ && failed) print stamp($0) " ACDB_ION_ALLOC_FAILURE (details omitted)";
    if (s ~ /core_custom_topologies|custom topology|custom topolog/ && failed) print stamp($0) " ACDB_CUSTOM_TOPOLOGY_FAILURE (details omitted)";
    if (s ~ /get_afe_common_table_size|afe.common.table|afe common table|cal_data[.]cal_size/ && failed) print stamp($0) " ACDB_AFE_COMMON_TABLE_FAILURE (details omitted)";
    if (s ~ /msm_audio_cal/ && failed) print stamp($0) " ACDB_AUDIO_CAL_ENDPOINT_FAILURE (details omitted)";
    if (s ~ /permission denied|avc:.*denied/) print stamp($0) " AUDIO_HAL_PERMISSION_DENIAL (details omitted)";
    fflush()
}'
'@
$PstoreMetadata = @'
if ! ls /sys/fs/pstore >/dev/null 2>&1; then printf 'PSTORE_UNAVAILABLE\n'; exit 1; fi
n=0
for f in /sys/fs/pstore/dmesg-ramoops* /sys/fs/pstore/console-ramoops* /sys/fs/pstore/dmesg-pstore* /sys/fs/pstore/console-pstore*; do
    [ -f "$f" ] || continue
    n=$((n+1))
done
printf 'PSTORE_KERNEL_FILE_COUNT=%s (contents not exported)\n' "$n"
'@
function New-LogStream([string]$Name) {
    # FileOptions.WriteThrough alone does NOT disable .NET FileStream's
    # own user-space write buffer. The real 27-byte marker was visible only
    # on Dispose with the previous 4096-byte buffer. bufferSize=1 disables
    # buffered small-chunk accumulation; no competing Flush on CopyToAsync.
    return [System.IO.FileStream]::new($Name,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read,1,[IO.FileOptions]::WriteThrough)
}
function Start-Live {
    Mark 'BEGIN safe allowlisted live kernel trace (no raw calibration/log payload)'
    $lo=$null; $le=$null; $p=$null
    try {
        $lo=New-LogStream $liveOut; $le=New-LogStream $liveErr
        $command='dmesg -w | '+$SafeKernelObserver
        $p=[System.Diagnostics.Process]::Start((AdbInfo @('-s',$Serial,'shell',($command -replace '\r\n',[string][char]10))))
        $script:live=[pscustomobject]@{
            Process=$p;Output=$lo;Error=$le
            OutTask=$p.StandardOutput.BaseStream.CopyToAsync($lo)
            ErrTask=$p.StandardError.BaseStream.CopyToAsync($le)
        }
        # Wait for ACTUAL marker on the current still-running capture,
        # not just process presence or a different one-shot dmesg output.
        Wait-LiveTraceReady
    } catch {
        if (!$script:live) {
            if ($p) { try {$p.Kill()} catch {}; $p.Dispose() }
            if ($lo) { $lo.Dispose() }
            if ($le) { $le.Dispose() }
        }
        throw
    }
}
function Stop-Live {
    if (!$script:live) { return }
    $p=$script:live.Process
    try {
        if (!$p.HasExited) {$p.Kill();[void]$p.WaitForExit(3000)}
        if (!$script:live.OutTask.Wait(3000) -or !$script:live.ErrTask.Wait(3000)) {
            throw 'Live pipe drain timed out; retained file may be incomplete.'
        }
    } catch { $script:exitCode=1; Mark ('Observer ended: '+$_.Exception.Message) }
    finally {
        $script:live.Output.Dispose();$script:live.Error.Dispose();$p.Dispose()
        $script:live=$null
        Mark 'END safe live trace'
        if (Test-Path -LiteralPath $liveOut) {
            Log ('=== SAFE LIVE KERNEL MARKERS ==='+[Environment]::NewLine+[IO.File]::ReadAllText($liveOut))
        }
        if ((Test-Path -LiteralPath $liveErr) -and (Get-Item -LiteralPath $liveErr).Length -gt 0) {
            Mark 'Live observer stderr exists (local file only); inspect on your own host.'
        }
    }
}
function Assert-LiveTransport {
    if (!$script:live -or $script:live.Process.HasExited) {
        throw 'Actual live trace process unavailable or exited. No further action.'
    }
    if ($script:live.OutTask.IsFaulted -or $script:live.ErrTask.IsFaulted -or
        $script:live.OutTask.IsCanceled -or $script:live.ErrTask.IsCanceled) {
        throw 'Actual live trace output failed/cancelled. No further action.'
    }
    if ($script:live.OutTask.IsCompleted) {
        throw 'Actual live stdout closed unexpectedly. No further action.'
    }
}
function Read-CurrentSafeLive {
    # Preserve Windows sharing compatibility: the writer allows readers;
    # the reader permits the already-open writer. Distinguish unreadable
    # from legitimately empty file; never swallow sharing or disk errors.
    $last=$null
    for ($i=0; $i -lt 5; $i++) {
        $f=$null; $reader=$null
        try {
            $f=[IO.File]::Open($liveOut,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
            $reader=[IO.StreamReader]::new($f)
            return $reader.ReadToEnd()
        } catch {
            $last=$_.Exception.Message
        } finally {
            if ($reader) { $reader.Dispose() }
            elseif ($f) { $f.Dispose() }
        }
        if ($i -lt 4) { Start-Sleep -Milliseconds 100 }
    }
    throw ('Actual live trace file read failed: '+$last)
}
function Wait-LiveTraceReady {
    $timer=[Diagnostics.Stopwatch]::StartNew()
    $last='live file is still empty or marker not received'
    while ($timer.Elapsed.TotalSeconds -lt 10) {
        Assert-LiveTransport
        $text=''
        try {$text=Read-CurrentSafeLive}
        catch {$last=$_.Exception.Message}
        # The marker is the exact first output of the safe AWK stream.
        # Read it directly while the writer remains open. Never accept
        # the independently dumped dmesg marker or a previous log file.
        if ($text -cmatch '(?m)^SAFE_KERNEL_FILTER_ACTIVE\r?$') {
            Assert-LiveTransport
            Mark 'LIVE_TRACE_READY=1 (actual current writer still open)'
            return
        }
        Start-Sleep -Milliseconds 200
    }
    throw ('Actual live trace startup marker missing after 10s. '+$last+'; no action.')
}
function Has-ObservedFault([string]$Safe) {
    return ($Safe -match '(?im)(KERNEL_IOMMU_FAULT_OBSERVED|KERNEL_FATAL_OBSERVED|Flame protected paired amp (?:open|health|close) failed=|Flame protection latched;)')
}
function Summarize-SafeEvidence([string]$Safe) {
    # This is current-boot observed evidence, not authorization to unmute.
    $markers=[ordered]@{
        Genuine_HAL_registration='Flame normal HAL type39 V3 step=53 ret=0 stage=3'
        Genuine_HAL_release='Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback'
        PerUnit_original_source='Flame normal per-unit original Cirrus source accepted'
        Actual_RX_source='Flame normal AFE RX source verified'
        Actual_TX_source='Flame normal AFE TX source verified'
        Actual_RX_topology_common_ACK='Flame normal AFE RX topology/common ACK'
        Actual_TX_topology_common_ACK='Flame normal AFE TX topology/common ACK'
        Protected_RX_group_ON_ACK='Flame AFE protected RX group ON ACK'
        Protected_TX_group_ON_ACK='Flame AFE protected TX group ON ACK'
        Protected_RX_START_ACK='Flame AFE protected RX START ACK'
        Protected_TX_START_ACK='Flame AFE protected TX START ACK'
        Actual_paired_Cirrus_ACK='Flame normal Cirrus paired config/usecase ACK'
        Stock_VI_report_matches='Flame normal stock VI report flags/R/Z matches accepted source'
        Driver_combined_health_verified='Flame normal protected playback health verified'
        Real_normal_RX_BE_borrow='Flame AFE normal RX BE adopted existing START ACK; no new START'
        Paired_amp_unmute_actual_readback='Flame protected paired amp unmute readback PASS'
        Paired_amp_close_actual_readback='Flame protected paired amp close readback PASS'
    }
    foreach($key in $markers.Keys) {
        $observed=$Safe -match [regex]::Escape($markers[$key])
        Mark ('EVIDENCE_'+$key+'='+[int]$observed)
    }
    $asm=$Safe -match '(?m)Flame normal ASM OPEN/FORMAT/PP ACK fe=[0-9]+ session=[1-9][0-9]* app=(69936|69940)$'
    $adm=$Safe -match '(?m)Flame normal ADM OPEN/MATRIX/PP ACK fe=[0-9]+ session=[1-9][0-9]* app=(69936|69940)$'
    Mark ('EVIDENCE_Normal_ASM_actual_ACK='+[int]$asm)
    Mark ('EVIDENCE_Normal_ADM_actual_ACK='+[int]$adm)
    if (Has-ObservedFault $Safe) {
        Mark 'OBSERVED_FAILURE: actual protection/transport/fault evidence. Do not force or continue test.'
        $script:exitCode=1
    }
    Mark 'Physical sound audible is unverified until the person hears actual normal playback. No ACK, PCM state, telemetry match, or gate readback alone proves it.'
}
$PersistProbe = @'
# Read-only original persist exposure. This runs on the user-owned device only.
# Caller sets prepare=0 (default metadata-only) or explicitly approved prepare=1.
# The only writes are mkdir of independent mountpoint in verified RAM tmpfs.
# No original file contents are opened, printed, copied or hashed by this helper.
base=/mnt/vendor/persist
source=/mnt/vendor/flame-persist-ro
stock_audio="$base/audio"
stock_cal="$stock_audio/audio.cal"
source_audio="$source/audio"
source_cal="$source_audio/audio.cal"
stop() { printf 'PERSIST_STOP=%s\n' "$1"; exit "${2:-3}"; }
exact_dir() { [ -d "$1" ] && [ ! -L "$1" ] && [ "$(readlink -f "$1" 2>/dev/null)" = "$1" ]; }
exact_file() { [ -f "$1" ] && [ ! -L "$1" ] && [ "$(readlink -f "$1" 2>/dev/null)" = "$1" ]; }
# Query typed stat fields separately. Do not infer successful metadata from one
# combined stat format string; unsupported/non-numeric fields are failures.
meta() {
    local d i s h v
    d=$(stat -c %d "$1" 2>/dev/null) || return 1
    i=$(stat -c %i "$1" 2>/dev/null) || return 1
    s=$(stat -c %s "$1" 2>/dev/null) || return 1
    h=$(stat -c %h "$1" 2>/dev/null) || return 1
    for v in "$d" "$i" "$s" "$h"; do
        case "$v" in ''|*[!0-9]*) return 1;; esac
    done
    printf '%s:%s:%s:%s\n' "$d" "$i" "$s" "$h"
}
identity() { stat -c '%d:%i' "$1" 2>/dev/null; }
dev_id() { stat -c %d "$1" 2>/dev/null; }
empty_dir() { local listing; exact_dir "$1" && listing=$(ls -A "$1" 2>/dev/null) && [ -z "$listing" ]; }

# Exact visible mount, original ext4 device/root, all required mount flags,
# readonly superblock, and actual ext4 no-journal-replay option. No guessed IDs.
mount_proof() {
    local mf=$1 path=$2 root=$3
    [ -r "$mf" ] || { printf 'unavailable\n'; return; }
    awk -v path="$path" -v root="$root" -v dev="$major" '
      function opt(list,name) { return index("," list ",", "," name ",") > 0 }
      NF>=10 { records++ }
      $5==path {
        seen++;
        for (i=7;i<=NF;i++) if ($i=="-") {
          if ($3==dev && $4==root && $(i+1)=="ext4" &&
            opt($6,"ro") && opt($6,"nosuid") && opt($6,"nodev") &&
            opt($6,"noexec") && opt($6,"noatime") && opt($(i+3),"ro") &&
            (opt($(i+3),"noload") || opt($(i+3),"norecovery"))) valid++;
          break;
        }
      }
      END { if (!records) print "unavailable"; else if (!seen) print "absent";
        else if (seen==1 && valid==1) print "valid"; else print "invalid" }' "$mf"
}
mount_triplet() {
    local p=$1 r=$2
    printf '%s:%s:%s\n' "$(mount_proof /proc/self/mountinfo "$p" "$r")" \
        "$(mount_proof /proc/1/mountinfo "$p" "$r")" "$(mount_proof "$hal_file" "$p" "$r")"
}
# Permit only the exact existing original mount(s); do not cover other mounts.
# Existing unrelated security subdirectories are not examined or changed.
mount_inventory_ok() {
    local mf=$1 mode=$2
    [ -r "$mf" ] || return 1
    awk -v src="$source" -v base="$base" -v audio="$stock_audio" -v cal="$stock_cal" -v dev="$major" -v mode="$mode" '
      NF>=10 {
        records++;
        if ($3==dev) {
          if (mode=="full") { if ($5!=base || $4!="/") bad++ }
          else if (!(($5==src && $4=="/") || ($5==audio && $4=="/audio"))) bad++
        }
        if (mode=="full" && ($5==src || index($5,src "/")==1 || $5==audio || index($5,audio "/")==1)) bad++;
        if (mode!="full") {
          if ($5==base || $5=="/mnt/vendor") bad++;
          if (($5==src || index($5,src "/")==1) && !($5==src && $3==dev && $4=="/")) bad++;
          if (($5==audio || index($5,audio "/")==1) &&
              !(($5==audio && $3==dev && $4=="/audio"))) bad++;
        }
      }
      END { exit (!records || bad)?1:0 }' "$mf"
}
check_ram_mnt() {
    [ -r "$1" ] || return 1
    awk '$5=="/mnt" { n++; for(i=7;i<=NF;i++) if($i=="-"){ if($4=="/" && $(i+1)=="tmpfs" && index("," $6 ",",",rw,")) good++; break } } END {exit (n==1 && good==1)?0:1}' "$1"
}
ensure_empty_ram_dir() {
    local p=$1
    if [ -e "$p" ] || [ -L "$p" ]; then
        empty_dir "$p" || stop "mountpoint not empty or exact directory; do not shadow existing data"
    else
        [ "$prepare" = 1 ] || stop "required RAM mountpoint absent; passive only" 2
        mkdir -m 0755 "$p" || stop "ordinary RAM mountpoint mkdir rejected; no bypass" 4
        empty_dir "$p" || stop "new mountpoint not positively empty/exact"
    fi
    [ "$(dev_id "$p")" = "$ram_dev" ] || stop "mountpoint outside actual /mnt tmpfs"
}
verify_cal_metadata() {
    local info label bytes links
    exact_file "$1" || stop "genuine original calibration missing, nonregular or redirected"
    # Actual public metadata only, even on failure. Never read file contents.
    bytes=$(stat -c %s "$1" 2>/dev/null) || bytes=UNAVAILABLE
    links=$(stat -c %h "$1" 2>/dev/null) || links=UNAVAILABLE
    case "$bytes" in ''|*[!0-9]*) bytes=UNAVAILABLE;; esac
    case "$links" in ''|*[!0-9]*) links=UNAVAILABLE;; esac
    printf 'PERSIST_CAL_STORAGE_BYTES=%s\nPERSIST_CAL_LINKS=%s\n' "$bytes" "$links"
    label=$(ls -ldnZ "$1" 2>/dev/null) || stop "calibration label/metadata inaccessible"
    printf '%s\n' "$label" | grep -Eq '(^|[[:space:]])u:object_r:persist_audio_file:s0([[:space:]]|$)' || stop "original calibration SELinux label mismatch"
    printf 'PERSIST_CAL_LABEL_OK=1\n'
    info=$(meta "$1") || stop "original calibration typed stat metadata unsupported or inaccessible"
    # Actual OEM HAL fread(24,1) was verified; this unit's genuine original
    # file is exactly 32 B storage with a 24 B native prefix. Never accept
    # arbitrary >=24, truncate the file, inspect/log tail, or use a substitute.
    case "$bytes" in 24|32) :;; *) stop "original calibration storage size not exact supported 24/32";; esac
    [ "$links" = 1 ] || stop "original calibration not single-link regular file"
    case "$info" in *:"$bytes":1) :;; *) stop "original calibration metadata changed during checks";; esac
    printf 'PERSIST_CAL_STOCK_READ_BYTES=24\n' 
}
verify_shared_ns() {
    local a b c
    a=$(readlink /proc/self/ns/mnt 2>/dev/null) || stop "shell mount namespace unavailable"
    b=$(readlink /proc/1/ns/mnt 2>/dev/null) || stop "init mount namespace unavailable"
    c=$(readlink "/proc/$hal/ns/mnt" 2>/dev/null) || stop "actual HAL mount namespace unavailable"
    [ -n "$a" ] && [ "$a" = "$b" ] && [ "$a" = "$c" ] || stop "ordinary shell lacks exact shared init/HAL namespace; no mount"
}
verify_locks() {
    [ "$(getenforce)" = Enforcing ] || stop "SELinux not Enforcing"
    [ "$(cat "/sys/class/block/$block/ro" 2>/dev/null)" = 1 ] || stop "physical persist RO lock not proven"
}
check_inventory_all() {
    local mf
    for mf in /proc/self/mountinfo /proc/1/mountinfo "$hal_file"; do
        mount_inventory_ok "$mf" "$1" || stop "unexpected existing persist/source/audio mount; no modification"
    done
}

# Resolve actual original GPT child through normal stock by-name paths.
dev=
for alias in /dev/block/platform/soc/1d84000.ufshc/by-name/persist /dev/block/bootdevice/by-name/persist; do
    [ -e "$alias" ] || continue
    resolved=$(readlink -f "$alias") || stop "stock by-name resolution unavailable"
    [ -n "$resolved" ] && [ -b "$resolved" ] || stop "resolved persist is not a block device"
    [ -z "$dev" ] || [ "$dev" = "$resolved" ] || stop "stock aliases disagree"
    dev=$resolved
done
[ -n "$dev" ] || stop "original persist by-name device unavailable"
printf '%s\n' "$dev" | grep -Eq '^/dev/block/sd[a-z]+[0-9]+$' || stop "not exact UFS GPT child"
block=${dev##*/}
[ "$(grep -c '^PARTNAME=persist$' "/sys/class/block/$block/uevent" 2>/dev/null)" = 1 ] || stop "actual GPT PARTNAME not uniquely persist"
verify_locks
major=$(cat "/sys/class/block/$block/dev" 2>/dev/null) || stop "actual block identity inaccessible"
printf '%s\n' "$major" | grep -Eq '^[0-9]+:[0-9]+$' || stop "invalid block identity"
printf 'PERSIST_GPT_MATCH=1\nPERSIST_BLOCK_RO=1\nPERSIST_BLOCK=%s\n' "$dev"
exact_dir /mnt/vendor && exact_dir "$base" || stop "stock mount parent path missing or redirected"
[ -L /persist ] && [ "$(readlink -f /persist)" = "$base" ] || stop "original stock /persist alias unavailable"

# Only actual original audio HAL, never inspect unrelated processes.
hal=
ids=$(pidof android.hardware.audio.service 2>/dev/null || true)
for pid in $ids; do
    case "$pid" in ''|*[!0-9]*) stop "invalid normal HAL process identity";; esac
    [ -r "/proc/$pid/attr/current" ] || continue
    domain=$(tr -d '\000' <"/proc/$pid/attr/current")
    case "$domain" in u:r:hal_audio_default:s0|u:r:hal_audio_default:s0:*)
        [ "$(readlink "/proc/$pid/exe" 2>/dev/null)" = /vendor/bin/hw/android.hardware.audio.service ] || continue
        [ -z "$hal" ] || stop "multiple actual normal HAL processes"
        hal=$pid;;
    esac
done
[ -n "$hal" ] || stop "actual normal HAL namespace unavailable" 2
hal_file="/proc/$hal/mountinfo"
full=$(mount_triplet "$base" /)
src=$(mount_triplet "$source" /)
sub=$(mount_triplet "$stock_audio" /audio)
file=$(mount_triplet "$stock_cal" /audio/audio.cal)
printf 'PERSIST_EXISTING_FULL=%s\nPERSIST_SOURCE_MOUNT=%s\nPERSIST_AUDIO_SUBTREE_BIND=%s\nPERSIST_AUDIO_FILE_BIND=%s\n' "$full" "$src" "$sub" "$file"

# An already legitimate full stock mount may remain, but this helper NEVER
# creates one. That would hide the synthetic security dirs used by this boot.
if [ "$full" = valid:valid:valid ]; then
    [ "$src:$sub:$file" = absent:absent:absent:absent:absent:absent:absent:absent:absent ] || stop "ambiguous existing full persist and alternate mounts"
    check_inventory_all full
    exact_dir "$stock_audio" || stop "original stock audio directory redirected"
    verify_cal_metadata "$stock_cal"
    verify_locks
    printf 'PERSIST_MODE=existing-full-original\nPERSIST_READONLY_SOURCE_METADATA_OK=1\n'
    exit 0
fi
[ "$full" = absent:absent:absent ] || stop "stock persist full mount invalid or differently visible; no modification"
check_inventory_all alternate
for mf in /proc/self/mountinfo /proc/1/mountinfo "$hal_file"; do
    check_ram_mnt "$mf" || stop "actual /mnt RAM tmpfs not proven in all namespaces"
done
ram_dev=$(dev_id /mnt) || stop "RAM tmpfs device identity inaccessible"
[ -n "$ram_dev" ] && [ "$(dev_id /mnt/vendor)" = "$ram_dev" ] && [ "$(dev_id "$base")" = "$ram_dev" ] || stop "stock parent not same actual RAM tmpfs"
# Preserve both live security directories, including their underlying inode.
exact_dir "$base/data" && exact_dir "$base/secnvm" || stop "expected original RAM security directories missing"
security_data=$(identity "$base/data") || stop "data inode unknown"
security_secnvm=$(identity "$base/secnvm") || stop "secnvm inode unknown"
[ "$(dev_id "$base/data")" = "$ram_dev" ] && [ "$(dev_id "$base/secnvm")" = "$ram_dev" ] || stop "security directories are not original verified RAM tmpfs"
printf 'PERSIST_SECURITY_DIRS_PRESERVED_PRE=1\n'
# No need to mount anything if the only approved empty audio target is unavailable.
if [ "$sub:$file" = absent:absent:absent:absent:absent:absent ]; then
    exact_dir "$stock_audio" && [ "$(dev_id "$stock_audio")" = "$ram_dev" ] || stop "existing stock RAM audio mountpoint unavailable"
    empty_dir "$stock_audio" || stop "stock RAM audio directory not empty; do not expose alternate persist"
fi

# Create/mount original block ONLY in its independent exact empty RAM dir.
case "$src" in
    valid:valid:valid) exact_dir "$source" || stop "existing source redirected";;
    absent:absent:absent)
        [ "$sub:$file" = absent:absent:absent:absent:absent:absent ] || stop "target bind exists without original source mount"
        [ "$prepare" = 1 ] || stop "alternate original source absent; passive only" 2
        verify_shared_ns
        ensure_empty_ram_dir "$source"
        verify_locks
        printf 'PERSIST_SOURCE_RO_NOLOAD_MOUNT_ATTEMPT=1\n'
        mount -t ext4 -o ro,noload,nosuid,nodev,noexec,noatime "$dev" "$source" || stop "ordinary original RO noload source mount rejected; no bypass/retry" 4
        [ "$(mount_triplet "$source" /)" = valid:valid:valid ] || stop "independent original RO noload source not proven; do not bind"
        ;;
    *) stop "source mount not exact original RO noload in all namespaces";;
esac
check_inventory_all alternate
verify_locks
[ "$(mount_triplet "$source" /)" = valid:valid:valid ] || stop "actual independent source mount not currently proven"
printf 'PERSIST_SOURCE_RO_NOLOAD_VERIFIED=1\n'
exact_dir "$source_audio" || stop "genuine original audio directory missing or redirected"
verify_cal_metadata "$source_cal"
source_info=$(meta "$source_cal") || stop "original file identity inaccessible"
source_audio_id=$(identity "$source_audio") || stop "original audio directory identity inaccessible"

# Existing genuine matching binding may be accepted unchanged.
case "$sub:$file" in
    valid:valid:valid:absent:absent:absent) mode=audio-subtree;;
    absent:absent:absent:absent:absent:absent)
        [ "$prepare" = 1 ] || stop "original source present but stock audio bind absent; passive only" 2
        verify_shared_ns
        # The real device already has this exact existing RAM audio directory.
        # No alternative single-file bind, no new stock directory/file, and
        # never hide existing contents (even a zero-byte audio.cal).
        exact_dir "$stock_audio" || stop "existing stock RAM audio directory unavailable or redirected"
        [ "$(dev_id "$stock_audio")" = "$ram_dev" ] || stop "stock audio directory not original RAM tmpfs"
        empty_dir "$stock_audio" || stop "stock audio directory not empty; do not bind or modify it"
        verify_locks
        printf 'PERSIST_BIND_AUDIO_SUBTREE_ATTEMPT=1\n'
        mount -o bind "$source_audio" "$stock_audio" || stop "ordinary original audio subtree bind rejected; no other mount or retry" 4
        mode=audio-subtree
        ;;
    *) stop "actual audio mount is ambiguous, nonoriginal or invalid; do not modify";;
esac
verify_locks
check_inventory_all alternate
[ "$(mount_triplet "$source" /)" = valid:valid:valid ] || stop "independent source mount changed"
case "$mode" in
    audio-subtree)
        [ "$(mount_triplet "$stock_audio" /audio)" = valid:valid:valid ] && [ "$(mount_triplet "$stock_cal" /audio/audio.cal)" = absent:absent:absent ] || stop "audio subtree exact RO/noload bind not proven"
        [ "$(identity "$stock_audio")" = "$source_audio_id" ] || stop "stock audio directory is not same original inode";;

esac
verify_cal_metadata "$stock_cal"
[ "$(meta "$stock_cal")" = "$source_info" ] && [ "$(meta "$source_cal")" = "$source_info" ] || stop "stock and source calibration are not same exact original inode"
exact_dir "$base/data" && exact_dir "$base/secnvm" && [ "$(identity "$base/data")" = "$security_data" ] && [ "$(identity "$base/secnvm")" = "$security_secnvm" ] || stop "security directories changed; no playback"
verify_locks
printf 'PERSIST_MODE=%s\nPERSIST_SOURCE_RO_NOLOAD=1\nPERSIST_AUDIO_BIND_RO_NOLOAD=1\nPERSIST_ORIGINAL_CAL_SAME_INODE=1\nPERSIST_SECURITY_DIRS_PRESERVED_POST=1\nPERSIST_CAL_REGULAR=1\nPERSIST_CAL_STORAGE_24_OR_32=1\nPERSIST_CAL_STOCK_READ_BYTES=24\nPERSIST_CAL_LABEL_OK=1\nPERSIST_READONLY_SOURCE_METADATA_OK=1\n' "$mode"
printf 'No calibration bytes were read, copied or exported. Original kernel provider still validates same-device source and ordinary HAL credentials.\n'
'@
# R16 one-shot real init service isolation. Kernel parameter is final-contract
# specific; old R14 builds fail this check, not silently run ordinary controls.
$R16Param='/sys/module/flame_audio_owner/parameters/normal_init'
$R16IdentityProbe=@'
state=$(getprop init.svc.vendor.audio-hal)
printf 'R16_HAL_INIT=%s\n' "$state"
ids=$(pidof android.hardware.audio.service 2>/dev/null || true)
set -- $ids
printf 'R16_HAL_PID_COUNT=%s\n' "$#"
if [ "$#" = 1 ]; then
    p=$1
    case "$p" in ''|*[!0-9]*) exit 4;; esac
    domain=$(tr -d '\000' <"/proc/$p/attr/current" 2>/dev/null) || exit 4
    exe=$(readlink "/proc/$p/exe" 2>/dev/null) || exit 4
    good=0
    if [ "$exe" = /vendor/bin/hw/android.hardware.audio.service ]; then
        case "$domain" in u:r:hal_audio_default:s0|u:r:hal_audio_default:s0:*) good=1;; esac
    fi
    printf 'R16_HAL_PID=%s\nR16_HAL_NORMAL_IDENTITY=%s\n' "$p" "$good"
fi
'@
function R16-State {
    $value=Scalar 'R16 exact normal_init state' ('cat '+$R16Param)
    if (@('unarmed','armed','consumed') -cnotcontains $value) {
        throw 'R16 exact one-shot parameter unavailable/unknown. No old diagnostic fallback.'
    }
    return $value
}
function R16-HalIdentity {
    $r=Phone 'R16 actual init HAL state, process, identity' $R16IdentityProbe 12 -Required
    $stateRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R16_HAL_INIT=[a-z]+$'})
    $countRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R16_HAL_PID_COUNT=\d+$'})
    if ($stateRows.Count -ne 1 -or $countRows.Count -ne 1) {throw 'Actual original HAL state unknown.'}
    $count=[int]$countRows[0].Substring('R16_HAL_PID_COUNT='.Length)
    $idRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R16_HAL_PID=[1-9][0-9]*$'})
    $pidValue=if ($idRows.Count -eq 1) {[int]$idRows[0].Substring('R16_HAL_PID='.Length)} else {0}
    $normal=($r.Out -cmatch '(?m)^R16_HAL_NORMAL_IDENTITY=1\r?$')
    return [pscustomobject]@{State=$stateRows[0].Substring('R16_HAL_INIT='.Length); Count=$count; ProcessId=$pidValue; Normal=$normal}
}
function R16-LiveCheck {
    Assert-LiveTransport
    $safe=Read-CurrentSafeLive
    if (!$safe -or $safe -cnotmatch '(?m)^SAFE_KERNEL_FILTER_ACTIVE\r?$') {throw 'Actual safe live trace marker missing. No further action.'}
    if (Has-ObservedFault $safe) {throw 'Kernel/protection fault observed. No further action.'}
    if ($script:armOffset -ge 0 -and $safe.Length -ge $script:armOffset) {
        $current=$safe.Substring($script:armOffset)
        if ($current -match 'Flame normal HAL postboot original source metadata ret=-[1-9][0-9]*' -or
            $current -match 'Flame AVCS R14 STOP step=[0-9]+ ret=-?[0-9]+; no retry') {
            throw 'Current-attempt actual original-source or remote calibration rejection. No repeat.'
        }
    }
}
function R16-StorageProof {
    # Read-only metadata, independently repeated against actual HAL namespace.
    # This prefix deliberately NEVER permits the existing optional mount branch.
    $r=Phone 'same-device original readonly persist metadata (no mount, no contents)' ('prepare=0'+[Environment]::NewLine+$PersistProbe) 45 -Required
    if ($r.Out -cnotmatch '(?m)^PERSIST_READONLY_SOURCE_METADATA_OK=1\r?$') {
        throw 'Original persist/cal metadata unavailable; do not arm. Complete separately approved ordinary read-only preparation first.'
    }
    Same-Phone
}
function R16-UptimeCheck {
    $uptime=(Scalar 'R16 actual uptime seconds' 'cat /proc/uptime') -split '\s+'
    [double]$number=0
    if (!$uptime.Count -or ![double]::TryParse($uptime[0],[Globalization.NumberStyles]::Float,[Globalization.CultureInfo]::InvariantCulture,[ref]$number) -or $number -lt 120) {
        throw 'Wait for actual completed and stable desktop for >=120 seconds of uptime; no arm.'
    }
}
function R16-RprocCheck {
    $r=Phone 'actual four remoteproc readiness' $RprocProbe 12 -Required
    $actual=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^RPROC=(slpi|modem|cdsp|adsp):running$'} | Sort-Object -Unique)
    if ($actual.Count -ne 4) {throw 'Four actual remoteproc running states not proven. No arm.'}
}
function R16-CreateAttemptLock {
    # Host-side accidental replay guard; authoritative device kernel remains once/boot.
    $filename=Join-Path $PSScriptRoot ('Flame-R16-HAL-init-'+$script:bootId+'.attempt')
    $file=$null
    try {
        $file=[System.IO.FileStream]::new($filename,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        $text=[Text.Encoding]::UTF8.GetBytes((Get-Date -Format o)+" boot="+$script:bootId+" serial="+$Serial+" no retry")
        $file.Write($text,0,$text.Length);$file.Flush($true)
        $script:attempted=$true
        Mark ('ONE_SHOT_BOOT_ATTEMPT_RECORDED='+$script:bootId)
    } catch {throw 'An attempt already exists or cannot be safely recorded for this boot; no stop/arm/start.'}
    finally {if ($file) {$file.Dispose()}}
}
function R16-AssertStorageABI {
    $abi=Scalar 'R16 actual driver calibration storage contract' 'cat /sys/module/flame_cirrus_persist_source/parameters/cal_storage_abi'
    if ($abi -cne 'storage=24,32 read=24') {
        throw 'This boot does not expose the exact R16 calibration storage contract. Do not arm or modify mounts using the R16 flow on an earlier image.'
    }
}
function Start-NormalHalOnce {
    Same-Phone
    R16-AssertStorageABI
    R16-LiveCheck
    R16-UptimeCheck
    if ((R16-State) -cne 'unarmed') {throw 'R16 normal initialization already armed/consumed; no retry.'}
    R16-RprocCheck
    $old=R16-HalIdentity
    if ($old.State -cne 'running' -or $old.Count -ne 1 -or !$old.Normal -or $old.ProcessId -lt 1) {
        throw 'Original actual vendor.audio-hal running process is not positively identified. No stop/arm/start.'
    }
    R16-StorageProof
    R16-LiveCheck
    if ((R16-State) -cne 'unarmed') {throw 'R16 state changed during passive checks. No action.'}
    # Recheck exact old PID before any change, not merely a service-name guess.
    $check=R16-HalIdentity
    if ($check.State -cne 'running' -or $check.Count -ne 1 -or !$check.Normal -or $check.ProcessId -ne $old.ProcessId) {
        throw 'Original HAL process changed during preflight; no mutation.'
    }
    R16-CreateAttemptLock
    Mark 'Explicit one-shot operation begins: original vendor.audio-hal stop; no force or retry.'
    [void](Phone 'R16 ordinary init ctl.stop exactly once' 'setprop ctl.stop vendor.audio-hal' 12 -Required)
    $timer=[Diagnostics.Stopwatch]::StartNew()
    $stopped=$false
    while ($timer.Elapsed.TotalSeconds -lt 20) {
        R16-LiveCheck
        $actual=R16-HalIdentity
        if ($actual.State -ceq 'stopped' -and $actual.Count -eq 0) {$stopped=$true;break}
        Start-Sleep -Seconds 1
    }
    if (!$stopped) {throw 'Confirmed stopped original service and absence of its process not observed; do not arm.'}
    Same-Phone
    R16-LiveCheck
    if ((R16-State) -cne 'unarmed') {throw 'R16 state not unarmed after stopped service; do not arm.'}
    $beforeArm=Read-CurrentSafeLive
    if ($beforeArm -cnotmatch '(?m)^SAFE_KERNEL_FILTER_ACTIVE\r?$') {throw 'Current live trace unreadable; do not arm.'}
    $script:armOffset=$beforeArm.Length
    Mark 'R16 exact original service stopped and old process absent. Arm once under existing permissions.'
    [void](Phone 'R16 one sanctioned arm write' ("printf 'arm\n' > "+$R16Param) 12 -Required)
    if ((R16-State) -cne 'armed') {throw 'Authoritative R16 state not armed before start; no retries.'}
    $actual=R16-HalIdentity
    if ($actual.State -cne 'stopped' -or $actual.Count -ne 0) {throw 'HAL reappeared before planned start; no duplicate start.'}
    Same-Phone
    R16-LiveCheck
    Mark 'R16 ordinary init start once; no direct executable launch or forced PCM.'
    [void](Phone 'R16 ordinary init ctl.start exactly once' 'setprop ctl.start vendor.audio-hal' 12 -Required)
    $timer.Restart()
    $confirmed=$false
    while ($timer.Elapsed.TotalSeconds -lt 40) {
        R16-LiveCheck
        $actual=R16-HalIdentity
        $state=R16-State
        if ($actual.State -ceq 'running' -and $actual.Count -eq 1 -and $actual.Normal -and $actual.ProcessId -gt 0 -and $actual.ProcessId -ne $old.ProcessId -and $state -ceq 'consumed') {
            $confirmed=$true;break
        }
        Start-Sleep -Seconds 1
    }
    if (!$confirmed) {throw 'No genuine new normal HAL PID with consumed R16 admission. No retry/restart.'}
    Mark ('R16_NEW_NORMAL_HAL_CONFIRMED=1 old_pid='+$old.ProcessId+' new_pid='+$actual.ProcessId)
    Same-Phone
    R16-StorageProof
    R16-RprocCheck
    R16-LiveCheck
    $script:halStarted=$true
}
function Wait-NormalRegistration {
    # No playback prompt until the newly started actual HAL has reached its
    # genuine, independent, current-attempt V3 registration and local release.
    $timer=[Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt 45) {
        R16-LiveCheck
        $text=Read-CurrentSafeLive
        if ($script:armOffset -ge 0 -and $text.Length -ge $script:armOffset) {
            $new=$text.Substring($script:armOffset)
            if ($new -match 'Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback' -and
                $new -match 'Flame normal HAL type39 V3 step=53 ret=0 stage=3') {
                Mark 'R16 current-attempt normal HAL V3 registration and local release observed. Ordinary playback only; hardware safety gate still authoritative.'
                return
            }
        }
        Start-Sleep -Seconds 1
    }
    throw 'Current-attempt genuine V3 registration not observed; no playback prompt. Preserve logs, no repeated init attempt.'
}

function Snapshot([string]$Phase) {
    Mark "SNAPSHOT $Phase"
    [void](Phone "$Phase uptime" 'cat /proc/uptime')
    [void](Phone "$Phase Q6ASM IOMMU identity" $Q6asmProbe 35)
    [void](Phone "$Phase dedicated calibration owner" $CalProbe 35)
    [void](Phone "$Phase remote processors" $RprocProbe)
    [void](Phone "$Phase battery" 'dumpsys battery' 15)
    [void](Phone "$Phase physical power supply" $PowerSupplyProbe 15)
    [void](Phone "$Phase vibrator" 'getprop init.svc.vendor.vibrator.cs40l25')
    [void](Phone "$Phase vibrator HAL" 'service check android.hardware.vibrator.IVibrator/default')
    [void](Phone "$Phase ALSA cards" 'cat /proc/asound/cards')
    [void](Phone "$Phase ALSA PCM" 'cat /proc/asound/pcm')
    [void](Phone "$Phase real calibration device metadata" $AudioEndpointProbe 20)
    [void](Phone "$Phase registered normal audio HAL" $AudioHalProbe 20)
    [void](Phone "$Phase PCM42 and playback status/parameters" $PcmProbe 15)
    [void](Phone "$Phase preserved pstore metadata only" $PstoreMetadata)
    [void](Phone "$Phase known safe kernel markers" ('dmesg | '+$SafeKernelObserver) 20)
    [void](Phone "$Phase classified normal HAL/ACDB errors only" ('logcat -d -s ACDB-LOADER audio_hw_primary | '+$SafeHalObserver) 20)
}
try {
    Mark "R16 normal protected audio observation / serial=$Serial"
    if (Test-Path -LiteralPath '.\adb.exe' -PathType Leaf) {
        $script:adb=(Resolve-Path -LiteralPath '.\adb.exe').Path
    } else {$script:adb=(Get-Command adb.exe -CommandType Application -ErrorAction Stop).Source}
    $devices=Adb -Arguments @('devices','-l') -Required
    $rows=@($devices.Out -split '\r?\n' | Where-Object {$_ -cmatch ('^'+[regex]::Escape($Serial)+'\s')})
    if ($rows.Count -ne 1 -or $rows[0] -cnotmatch ('^'+[regex]::Escape($Serial)+'\s+device(?:\s|$)')) {throw 'Exact authorized device unavailable.'}
    Same-Phone
    $uid=Scalar 'ADB identity' 'id -u'
    if ($Root -and $uid -eq '2000') {
        $script:restore=$true
        [void](Adb -Arguments @('-s',$Serial,'root') -Seconds 20 -Required)
        [void](Adb -Arguments @('-s',$Serial,'wait-for-device') -Seconds 25 -Required)
        Same-Phone
        $uid=Scalar 'after temporary root' 'id -u'
    }
    if ($uid -ne '0') {throw 'Kernel observer requires existing authorized ADB root; use -Root explicitly.'}
    if ($StartNormalHal -and !$Root) {throw 'Explicit -Root is required with -StartNormalHal; no action.'}
    [void](Phone 'verify kernel log access' 'dmesg >/dev/null' 15 -Required)
    Start-Live
    Snapshot 'BEFORE'
    if (Has-ObservedFault (Read-CurrentSafeLive)) { throw 'Current-boot actual protection/kernel fault; do not start playback or force a test.' }
    if ($StartNormalHal) {Start-NormalHalOnce}
    Mark 'Observing normal Android audio only; this script does not play, force PCM/feedback, modify mixers, or change protection.'
    if ($ObservePlayback) {
        if (!$script:halStarted) {throw 'Playback requested without a confirmed explicit R16 fresh HAL start; no playback prompt.'}
        Wait-NormalRegistration
        Write-Host 'Now use the normal Android player at low volume for 20-30 seconds, then pause. Stop on any fault or refusal. Never force a mixer, protection or unmute setting. This script only observes.'
    }
    $timer=[Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt $ObserveSeconds) {
        [void](Phone 'live PCM42/playback status counters (no sample data)' $PcmProbe 8)
        Start-Sleep -Seconds 2
        Assert-LiveTransport
        if (Has-ObservedFault (Read-CurrentSafeLive)) {
            Write-Host 'Actual protection/kernel failure observed. Pause normal playback now; do not force or repeat.'
            throw 'Protection/kernel failure observed during the live window.'
        }
    }
    Same-Phone
    Snapshot 'AFTER'
    $script:exitCode=0
    Mark 'PASSIVE_OBSERVATION_COMPLETE: actual PCM state/counters and matched protocol ACKs are software evidence, not a claim of physical feedback, current safety gate, or audible output.'
} catch {
    Mark ('STOP '+$_.Exception.Message)
    if ($script:attempted) {Mark 'R16 attempt already recorded for this boot. No second arm/stop/start/retry. Preserve logs.'}
} finally {
    try {Stop-Live} catch {$script:exitCode=1;Mark ('Observer closure failed: '+$_.Exception.Message)}
    if (Test-Path -LiteralPath $liveOut) {
        try {
            $safe=[IO.File]::ReadAllText($liveOut)
            if ($script:armOffset -ge 0 -and $safe.Length -ge $script:armOffset) {
                Mark '=== POST-ARM ONLY EVIDENCE (previous boot echo excluded) ==='
                Summarize-SafeEvidence $safe.Substring($script:armOffset)
            } else {Summarize-SafeEvidence $safe}
        }
        catch {$script:exitCode=1;Mark ('Safe evidence summary incomplete: '+$_.Exception.Message)}
    }
    if ($script:restore) {
        try {
            if ((Scalar 'restore-device' 'getprop ro.product.device') -cne 'flame') {throw 'Device changed.'}
            [void](Adb -Arguments @('-s',$Serial,'unroot') -Seconds 20 -Required)
            [void](Adb -Arguments @('-s',$Serial,'wait-for-device') -Seconds 25 -Required)
            if ((Scalar 'restored UID' 'id -u') -ne '2000') {throw 'UID restore failed.'}
            Mark 'ADB restored uid=2000'
        } catch {$script:exitCode=1;Mark ('Root restore unconfirmed: use .\adb.exe -s '+$Serial+' unroot')}
    }
    Write-Host ('Share safe observation report only: '+$report)
    if (Test-Path -LiteralPath $liveOut) {Write-Host ('Share safe allowlisted live log: '+$liveOut)}
}
exit $script:exitCode
