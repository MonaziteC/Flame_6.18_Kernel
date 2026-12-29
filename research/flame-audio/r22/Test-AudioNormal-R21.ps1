# R21 normal protected audio: default read-only observer; explicit one-shot HAL init only.
# No diagnostic controls, mixer writes, PCM triggers, mute or unmute.
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial='FLAME618',
    [switch]$Root,
    [ValidateRange(10,180)][int]$ObserveSeconds=90,
    [switch]$ObservePlayback,
    [switch]$StartNormalHal
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$stamp=(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+$PID
$report=Join-Path $PSScriptRoot "Flame-R21-NormalAudio-$stamp.txt"
$liveOut=Join-Path $PSScriptRoot "Flame-R21-NormalAudio-$stamp-live.log"
$liveErr=Join-Path $PSScriptRoot "Flame-R21-NormalAudio-$stamp-live.stderr.log"
$script:bootId=''
$script:restore=$false
$script:live=$null
$script:exitCode=1
$script:attempted=$false
$script:lifecycleTouched=$false
$script:armIssued=$false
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
        $id -notmatch '^[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F](-[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]){3}-[0-9a-fA-F]{12}$') {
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
    if (match($0, /(Flame normal Cirrus reject status_ok=[01] top_ok=[01] bottom_ok=[01]|Flame normal cal open phase=(credential|mode|provider) ret=-?[0-9]+|Flame normal cal ioctl phase=(credential|command|length|copy) (op=-?[0-9]+ bytes=-?[0-9]+ compat=[01] )?ret=-?[0-9]+|Flame normal cal request op=(200|201|203) type=-?[0-9]+ size=(32|36|40|44|48|52|248) extent=-?[0-9]+ phase=(decode|session|support|fallback|borrow|ledger-register|ledger-claim|owner-adopt|owner-revalidate|owner-set|ledger-is-claimed|ledger-release|owner-dealloc|hw-delay-noop|unsupported) ret=-?[0-9]+|Flame CVD matched wire hdr=0x[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F] pkt=[0-9]+ payload=-?[0-9]+ opcode=0x[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]|Flame CVD matched wire reject reason=(envelope|basic-size|remote-status|body-size|empty|unterminated|nonprintable) hdr=0x[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F] pkt=[0-9]+ payload=-?[0-9]+ opcode=0x[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F] err=-?[0-9]+|Flame CVD MVM GET ACK bytes=[0-9]+|Flame CVD MVM GET (failed|unavailable) err=-?[0-9]+|Flame normal native CORE V3 Ready ret=-?[0-9]+|FL20DEV 6 25 [0-9]+|FLAME-ION: alloc failed mask=0x[0-9a-fA-F]+ flags=0x[0-9a-fA-F]+ len=[0-9]+ rc=-?[0-9]+|Flame normal HAL deferred; no remote registration|Flame normal HAL postboot armed; no DSP command sent|Flame normal HAL postboot attempt consumed|Flame normal HAL postboot original source metadata ret=-?[0-9]+|Flame normal HAL type39 V3 step=[0-9]+ ret=-?[0-9]+ stage=[0-9]+|Flame CAL stock DMA window configured mask29 exact upper cap; no DSP access|Flame CAL mapped extent class=(invalid-sg|invalid-extent|u32-end-wrap|below-stock|above-stock|device-limit|stock) ret=-?[0-9]+; local DMA only|Flame AVCS transfer stopped phase=[0-9]+ called=[01] exact_send=[01]|Flame AVCS STOP diagnosis step=[0-9]+ matched_reject=[01] status=0x[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]|Flame AVCS R14 (MAP|REGISTER|UNMAP) ACK|Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback|Flame AVCS R14 STOP step=[0-9]+ ret=-?[0-9]+; no retry or guessed cleanup|Flame AVCS READY query ret=-?[0-9]+ state=0x[0-9a-fA-F]+|Flame normal clean standby (retired|new) generation=[0-9]+|Flame normal pre-unmute recovery new generation=[0-9]+|Flame normal per-unit original Cirrus source accepted|Flame normal media source app=(69936|69940) type=[0-9]+ captured mask=0x[0-9a-fA-F]+|Flame normal AFE (RX|TX) source verified|Flame normal AFE (RX|TX) topology\/common ACK|Flame normal AFE (RX|TX) apply_port ret=-?[0-9]+|Flame AFE protected (TX|RX) group (CFG|ON|OFF) ACK|Flame AFE protected (TX|RX) (START|STOP) ACK|Flame normal Cirrus paired config\/usecase ACK|Flame normal Cirrus (restore_case|apply_pair) ret=-?[0-9]+|Flame normal Cirrus config port=[0-9]+ stage=(fw|size|hash|plan) (ret=-?[0-9]+|bytes=[0-9]+)|Flame normal Cirrus get_temp wire ret=-?[0-9]+ err=-?[0-9]+ status=[0-9]+ rx=[01]|Flame normal Cirrus get_temp decode ret=-?[0-9]+ status=[0-9]+ mod_ok=[01] param_ok=[01] psize=[0-9]+ rsv=[0-9]+|Flame normal Cirrus stock health failed ret=-?[0-9]+ tries=[0-9]+|Flame normal stock VI report flags\/R\/Z matches accepted source|Flame normal protected playback health verified|Flame normal physical health stage=[a-z0-9_]+ ret=-?[0-9]+|Flame normal VI (tx_startup|tx_hw_params|tx_prepare) ret=-?[0-9]+|Flame normal VI (afe_prepare_lock|afe_prepare_unlock) dai=[0-9]+ ret=-?[0-9]+|Flame normal VI trigger cmd=[0-9]+ ret=-?[0-9]+|Flame normal PCM prepare fe=[0-9]+ stage=[a-z0-9_]+ ret=-?[0-9]+|Flame AFE normal RX BE adopted existing START ACK; no new START|Flame AFE normal RX BE released borrow; no STOP|Flame normal ASM OPEN\/FORMAT\/PP ACK fe=[0-9]+ session=[0-9]+ app=(69936|69940)|Flame normal ADM route fe=[0-9]+ session=[0-9]+ stage=[a-z0-9_]+ ret=-?[0-9]+|Flame normal ADM wire cmd=0x[0-9a-fA-F]+ rsp=0x[0-9a-fA-F]+ hdr=0x[0-9a-fA-F]+ pkt=[0-9]+ pay=-?[0-9]+ copp=0x[0-9a-fA-F]+ rsv=0x[0-9a-fA-F]+ status=0x[0-9a-fA-F]+ ret=-?[0-9]+|Flame normal ADM OPEN\/MATRIX\/PP ACK fe=[0-9]+ session=[0-9]+ app=(69936|69940)|Flame protected paired amp unmute readback PASS|Flame SAFE 514 right on left off dual VI readback PASS|Flame protected paired amp close readback PASS|Flame protected paired amp (open|health) failed=-?[0-9]+ close=-?[0-9]+\/-?[0-9]+|Flame protected paired amp close failed=-?[0-9]+|Flame VI normal output closure failed: -?[0-9]+|Flame physical output closure failed: -?[0-9]+|Flame protection latched; output kept off [(]IRQ I\/O -?[0-9]+[)])$/)) {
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
# Capture genuine native HAL init milestones only. No CVD string, calibration
# bytes, raw register, DMA/PCM data, arbitrary logcat message or app identity.
$NativeHalObserver=@'
awk '
BEGIN {print "SAFE_NATIVE_HAL_FILTER_ACTIVE";fflush()}
{
 if($3 !~ /^[0-9]+$/)next;
 if(match($0,/(Cirrus SP calibration IOCTL failure|original Cirrus native prefix rejected: -?[0-9]+|Flame Native init actual Google-Pixel-4 card matched|Flame Native init exact route XML hashes verified|Flame Native init current mixer ABI verified|Flame Native init OEM SMEM platform verified|Flame Native init exact readonly board dataset verified|Flame Native init real mixer ABI verified|Flame Native init real CVD 31-byte ABI verified|Flame Native init stock loader v4 enter|Flame Native init stock loader v4 ret=-?[0-9]+|Flame Native init genuine CORE V3 proof verified|Flame Native init genuine CORE V3 proof rejected ret=-?[0-9]+|Flame Native init Instance ID readback verified|Flame Native init ACDB terminal ret=-?[0-9]+|Flame Native protected Cirrus companion symbols loaded|Flame Native media real OEM app profile verified: (MM1|MM5)|Flame Native real playback write refused ret=-?[0-9]+|Flame Native init route\/config refusal ret=-?[0-9]+|Flame stock speaker asset selection rejected: -?[0-9]+|Flame native mixer ABI rejected: -?[0-9]+|Flame native platform XML rejected|Flame Native current CORE proof lost; no automatic retry|Flame Native real media profile rejected ret=-?[0-9]+)$/)) {
    if($1 ~ /^[0-9-]+$/ && $2 ~ /^[0-9:.]+$/)printf "%s %s pid=%s %s\n",$1,$2,$3,substr($0,RSTART,RLENGTH);
    else printf "pid=%s %s\n",$3,substr($0,RSTART,RLENGTH);
    fflush();
 }
}'
'@
$script:nativeLive=$null
$script:nativeArmOffset=-1
$script:nativePid=0
$nativeOut=Join-Path $PSScriptRoot "Flame-R21-NormalAudio-$stamp-native-live.log"
$nativeErr=Join-Path $PSScriptRoot "Flame-R21-NormalAudio-$stamp-native.stderr.log"
function Read-NativeCurrent {
    $f=$null;$r=$null;$last=''
    for($i=0;$i -lt 5;$i++) {
        try {$f=[IO.File]::Open($nativeOut,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite);$r=[IO.StreamReader]::new($f);return $r.ReadToEnd()}
        catch {$last=$_.Exception.Message}
        finally {if($r){$r.Dispose();$r=$null;$f=$null}elseif($f){$f.Dispose();$f=$null}}
        if($i -lt 4){Start-Sleep -Milliseconds 100}
    }
    throw ('Native safe live file unavailable: '+$last)
}
function Assert-NativeTransport {
    if(!$script:nativeLive -or $script:nativeLive.Process.HasExited -or $script:nativeLive.OutTask.IsCompleted -or $script:nativeLive.OutTask.IsFaulted -or $script:nativeLive.ErrTask.IsFaulted -or $script:nativeLive.OutTask.IsCanceled -or $script:nativeLive.ErrTask.IsCanceled){throw 'Actual native HAL live capture unavailable; no further action.'}
}
function Start-NativeLive {
    $lo=$null;$le=$null;$p=$null
    try {
        $lo=New-LogStream $nativeOut;$le=New-LogStream $nativeErr
        $command='logcat -b main -b system -b crash -v threadtime 2>/dev/null | '+$NativeHalObserver
        $p=[Diagnostics.Process]::Start((AdbInfo @('-s',$Serial,'shell',($command -replace '\r\n',[string][char]10))))
        $script:nativeLive=[pscustomobject]@{Process=$p;Output=$lo;Error=$le;OutTask=$p.StandardOutput.BaseStream.CopyToAsync($lo);ErrTask=$p.StandardError.BaseStream.CopyToAsync($le)}
        $t=[Diagnostics.Stopwatch]::StartNew()
        while($t.Elapsed.TotalSeconds -lt 10){Assert-NativeTransport;if((Read-NativeCurrent) -cmatch '(?m)^SAFE_NATIVE_HAL_FILTER_ACTIVE\r?$'){Mark 'NATIVE_LIVE_READY=1';return};Start-Sleep -Milliseconds 200}
        throw 'Actual native safe capture marker unavailable; no ARM.'
    } catch {if(!$script:nativeLive){if($p){try{$p.Kill()}catch{};$p.Dispose()};if($lo){$lo.Dispose()};if($le){$le.Dispose()}};throw}
}
function Stop-NativeLive {
    if(!$script:nativeLive){return}
    $p=$script:nativeLive.Process
    try {if(!$p.HasExited){$p.Kill();[void]$p.WaitForExit(3000)};if(!$script:nativeLive.OutTask.Wait(3000) -or !$script:nativeLive.ErrTask.Wait(3000)){throw 'Native drain timeout'}}
    catch {$script:exitCode=1;Mark ('Native capture ended '+$_.Exception.Message)}
    finally {$script:nativeLive.Output.Dispose();$script:nativeLive.Error.Dispose();$p.Dispose();$script:nativeLive=$null;Mark 'END safe native trace';if(Test-Path -LiteralPath $nativeOut){Log ('=== SAFE NATIVE HAL MARKERS ==='+[Environment]::NewLine+[IO.File]::ReadAllText($nativeOut))}}
}
function R21-CurrentNativeEvidence {
    Assert-NativeTransport
    $all=Read-NativeCurrent
    if($all -cnotmatch '(?m)^SAFE_NATIVE_HAL_FILTER_ACTIVE\r?$'){throw 'Native live marker missing; no further action.'}
    if($script:nativeArmOffset -lt 0 -or $all.Length -lt $script:nativeArmOffset -or $script:nativePid -lt 1){return ''}
    $rows=@($all.Substring($script:nativeArmOffset) -split '\r?\n' | Where-Object {$_ -match ('(?:^|\s)pid='+$script:nativePid+'\s')})
    return ($rows -join [Environment]::NewLine)
}
function R21-NativeLiveCheck {
    Assert-NativeTransport
    $native=R21-CurrentNativeEvidence
    if($native -match 'Cirrus SP calibration IOCTL failure|original Cirrus native prefix rejected|Flame Native init (?:stock loader v4 ret|ACDB terminal ret|genuine CORE V3 proof rejected ret|route/config refusal ret)=-?[1-9][0-9]*|Flame Native (?:real playback write refused|real media profile rejected) ret=-?[1-9][0-9]*|Flame (?:stock speaker asset selection rejected|native mixer ABI rejected|native platform XML rejected)|Flame Native current CORE proof lost'){
        throw 'Current actual native HAL rejected initialization/output. No repeat; pause if playing.'
    }
}
function R21-RequiredNativeInit($Text) {
    foreach($marker in @('Flame Native init actual Google-Pixel-4 card matched','Flame Native init exact route XML hashes verified','Flame Native init current mixer ABI verified','Flame Native init OEM SMEM platform verified','Flame Native init exact readonly board dataset verified','Flame Native init real mixer ABI verified','Flame Native init real CVD 31-byte ABI verified','Flame Native init stock loader v4 enter','Flame Native init stock loader v4 ret=0','Flame Native init genuine CORE V3 proof verified','Flame Native init Instance ID readback verified','Flame Native init ACDB terminal ret=0','Flame Native protected Cirrus companion symbols loaded')){
        if($Text -cnotmatch ('(?m)'+[regex]::Escape($marker)+'\r?$')){return $false}
    }
    return $true
}

function Has-ObservedFault([string]$Safe) {
    return ($Safe -match '(?im)(KERNEL_IOMMU_FAULT_OBSERVED|KERNEL_FATAL_OBSERVED|Flame protected paired amp (?:open|health|close) failed=|Flame VI normal output closure failed:|Flame physical output closure failed:|Flame protection latched;)')
}
function Summarize-SafeEvidence([string]$Safe) {
    # This is current-boot observed evidence, not authorization to unmute.
    $markers=[ordered]@{
        Actual_CVD_OEM_Wire='Flame CVD matched wire hdr=0x0181 pkt=36 payload=4 opcode=0x00011379'
        Actual_CVD_GET='Flame CVD MVM GET ACK bytes=31'
        CAL_Local_Stock_Extent='Flame CAL mapped extent class=stock ret=0; local DMA only'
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
        Safe514_right_only_readback='Flame SAFE 514 right on left off dual VI readback PASS'
        Paired_amp_close_actual_readback='Flame protected paired amp close readback PASS'
    }
    foreach($key in $markers.Keys) {
        $observed=$Safe -match [regex]::Escape($markers[$key])
        Mark ('EVIDENCE_'+$key+'='+[int]$observed)
    }
    $asm=$Safe -match '(?m)Flame normal ASM OPEN/FORMAT/PP ACK fe=[0-9]+ session=[1-9][0-9]* app=(69936|69940)\r?$'
    $adm=$Safe -match '(?m)Flame normal ADM OPEN/MATRIX/PP ACK fe=[0-9]+ session=[1-9][0-9]* app=(69936|69940)\r?$'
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
# R21 one-shot real init service isolation. Kernel parameter is final-contract
# specific; old R14 builds fail this check, not silently run ordinary controls.
$R21Param='/sys/module/flame_audio_owner/parameters/normal_init'
$R21IdentityProbe=@'
state=$(getprop init.svc.vendor.audio-hal)
printf 'R21_HAL_INIT=%s\n' "$state"
ids=$(pidof android.hardware.audio.service 2>/dev/null)
rc=$?
case "$rc" in 0) [ -n "$ids" ] || exit 4;; 1) [ -z "$ids" ] || exit 4;; *) exit 4;; esac
all=$(ps -AZ 2>/dev/null) || exit 4
[ -n "$all" ] || exit 4
cross=$(printf '%s\n' "$all" | awk '$NF=="android.hardware.audio.service" && $3 ~ /^[0-9]+$/ {print $3}' | sort -u)
actual=$(printf '%s\n' $ids | grep -E '^[0-9]+$' | sort -u)
[ "$cross" = "$actual" ] || exit 4
set -- $ids
printf 'R21_HAL_PID_COUNT=%s\n' "$#"
if [ "$#" = 1 ]; then
    p=$1
    case "$p" in ''|*[!0-9]*) exit 4;; esac
    domain=$(tr -d '\000' <"/proc/$p/attr/current" 2>/dev/null) || exit 4
    exe=$(readlink "/proc/$p/exe" 2>/dev/null) || exit 4
    good=0
    if [ "$exe" = /vendor/bin/hw/android.hardware.audio.service ]; then
        case "$domain" in u:r:hal_audio_default:s0|u:r:hal_audio_default:s0:*) good=1;; esac
    fi
    printf 'R21_HAL_PID=%s\nR21_HAL_NORMAL_IDENTITY=%s\n' "$p" "$good"
fi
'@
function R21-State {
    $value=Scalar 'R21 exact normal_init state' ('cat '+$R21Param)
    if (@('unarmed','armed','consumed') -cnotcontains $value) {
        throw 'R21 exact one-shot parameter unavailable/unknown. No old diagnostic fallback.'
    }
    return $value
}
function R21-HalIdentity {
    $r=Phone 'R21 actual init HAL state, process, identity' $R21IdentityProbe 12 -Required
    $stateRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R21_HAL_INIT=[a-z]+$'})
    $countRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R21_HAL_PID_COUNT=\d+$'})
    if ($stateRows.Count -ne 1 -or $countRows.Count -ne 1) {throw 'Actual original HAL state unknown.'}
    $count=[int]$countRows[0].Substring('R21_HAL_PID_COUNT='.Length)
    $idRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R21_HAL_PID=[1-9][0-9]*$'})
    $pidValue=if ($idRows.Count -eq 1) {[int]$idRows[0].Substring('R21_HAL_PID='.Length)} else {0}
    $normal=($r.Out -cmatch '(?m)^R21_HAL_NORMAL_IDENTITY=1\r?$')
    return [pscustomobject]@{State=$stateRows[0].Substring('R21_HAL_INIT='.Length); Count=$count; ProcessId=$pidValue; Normal=$normal}
}
function R21-LiveCheck {
    R21-NativeLiveCheck
    Assert-LiveTransport
    $safe=Read-CurrentSafeLive
    if (!$safe -or $safe -cnotmatch '(?m)^SAFE_KERNEL_FILTER_ACTIVE\r?$') {throw 'Actual safe live trace marker missing. No further action.'}
    if (Has-ObservedFault $safe) {throw 'Kernel/protection fault observed. No further action.'}
    if ($script:armOffset -ge 0 -and $safe.Length -ge $script:armOffset) {
        $current=$safe.Substring($script:armOffset)
        if ($current -match 'Flame CAL mapped extent class=(?:invalid-sg|invalid-extent|u32-end-wrap|below-stock|above-stock|device-limit)' -or
            $current -match 'Flame CAL mapped extent class=stock ret=-?[1-9][0-9]*' -or
            $current -match 'Flame AVCS transfer stopped phase=|Flame AVCS STOP diagnosis step=') {
            throw 'Actual current calibration local extent or typed AVCS transfer rejected/stopped. Preserve exact safe class/phase/matched status; no retry or guessed cleanup.'
        }
        if ($current -match 'Flame CVD matched wire reject reason=' -or $current -match 'Flame CVD MVM GET (?:failed|unavailable) err=-[1-9][0-9]*') {
            throw 'Current actual native CVD wire/GET rejected. No retry or extra DSP query; preserve safe structural logs.'
        }
        if ($current -match 'Flame normal HAL postboot original source metadata ret=-[1-9][0-9]*' -or
            $current -match 'Flame AVCS R14 STOP step=[0-9]+ ret=-?[0-9]+; no retry') {
            throw 'Current-attempt actual original-source or remote calibration rejection. No repeat.'
        }
    }
}
function R21-StorageProof {
    # Read-only metadata, independently repeated against actual HAL namespace.
    # This prefix deliberately NEVER permits the existing optional mount branch.
    $r=Phone 'same-device original readonly persist metadata (no mount, no contents)' ('prepare=0'+[Environment]::NewLine+$PersistProbe) 45 -Required
    if ($r.Out -cnotmatch '(?m)^PERSIST_READONLY_SOURCE_METADATA_OK=1\r?$') {
        throw 'Original persist/cal metadata unavailable; do not arm. Complete separately approved ordinary read-only preparation first.'
    }
    Same-Phone
}
function R21-UptimeCheck {
    $uptime=(Scalar 'R21 actual uptime seconds' 'cat /proc/uptime') -split '\s+'
    [double]$number=0
    if (!$uptime.Count -or ![double]::TryParse($uptime[0],[Globalization.NumberStyles]::Float,[Globalization.CultureInfo]::InvariantCulture,[ref]$number) -or $number -lt 120) {
        throw 'Wait for actual completed and stable desktop for >=120 seconds of uptime; no arm.'
    }
}
function R21-RprocCheck {
    $r=Phone 'actual four remoteproc readiness' $RprocProbe 12 -Required
    $actual=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^RPROC=(slpi|modem|cdsp|adsp):running$'} | Sort-Object -Unique)
    if ($actual.Count -ne 4) {throw 'Four actual remoteproc running states not proven. No arm.'}
}
# Exact integrated R21 kernel config, genuine SMEM/MVM binding, and native vendor.
# Never CALL CVD or CORE ALSA getters here: CVD is a real volatile DSP GET;
# CORE's caller proof is valid ONLY for the genuine normal HAL. Those two
# control existence/type/real values are verified by the native HAL itself
# and matched actual kernel+native current-attempt logs, not by a root mixer.
$R21MatchingProbe=@'
if command -v zcat >/dev/null 2>&1; then
    cfg=$(zcat /proc/config.gz 2>/dev/null | sha256sum | awk '{print $1}')
elif command -v gzip >/dev/null 2>&1; then
    cfg=$(gzip -dc /proc/config.gz 2>/dev/null | sha256sum | awk '{print $1}')
else exit 3; fi
[ "$cfg" = b015b3488d75c88696cda32b3097a074429264b52fc63c6dd67861ecce1c15db ] || { printf 'R21_IMAGE_CONFIG_MATCH=0\n'; exit 3; }
printf 'R21_IMAGE_CONFIG_MATCH=1\n'
[ "$(cat /sys/module/flame_q6mvm_version/parameters/cvd_wire_abi 2>/dev/null)" = 'oem=0181/36/4/00011379' ] || { printf 'R21_CVD_WIRE_ABI_MATCH=0\n'; exit 3; }
printf 'R21_CVD_WIRE_ABI_MATCH=1\n'
[ "$(cat /sys/module/flame_avcs_v3_transaction/parameters/reply_wire_abi 2>/dev/null)" = 'oem-v1/32;core=36/4,40/8;adm=40/8' ] || { printf 'R21_AUDIO_REPLY_WIRE_ABI_MATCH=0\n'; exit 3; }
printf 'R21_AUDIO_REPLY_WIRE_ABI_MATCH=1\n'
[ "$(cat /sys/module/flame_core_calibration_dma/parameters/cal_window_abi 2>/dev/null)" = 'stock-mask=29;start=0x10000000;end=0x1fffefff' ] || { printf 'R21_CAL_WINDOW_ABI_MATCH=0\n'; exit 3; }
printf 'R21_CAL_WINDOW_ABI_MATCH=1\n'
board=
for f in /sys/devices/soc0/hw_platform /sys/devices/system/soc/soc0/hw_platform; do
    [ -r "$f" ] || continue
    v=$(cat "$f" 2>/dev/null) || exit 3
    [ -z "$board" ] || [ "$board" = "$v" ] || exit 3
    board=$v
done
[ "$board" = OEM ] || { printf 'R21_GENUINE_SMEM_OEM=0\n'; exit 3; }
printf 'R21_GENUINE_SMEM_OEM=1\n'
count=0; bound=0
for d in /sys/bus/aprbus/devices/*; do
    [ -r "$d/of_node/compatible" ] || continue
    tr '\000' '\n' <"$d/of_node/compatible" | grep -Fxq qcom,q6mvm-version || continue
    count=$((count+1))
    [ "$(od -An -tx1 "$d/of_node/reg" 2>/dev/null | tr -d '[:space:]')" = 00000009 ] || exit 3
    [ -L "$d/driver" ] || continue
    drv=$(readlink -f "$d/driver" 2>/dev/null) || exit 3
    [ "${drv##*/}" = q6mvm-version ] && bound=$((bound+1))
done
printf 'R21_ACTUAL_MVM_SERVICE9_COUNT=%s\nR21_ACTUAL_MVM_BOUND_COUNT=%s\n' "$count" "$bound"
[ "$count" = 1 ] && [ "$bound" = 1 ] || exit 3
if ! grep -Fq 'Google-Pixel-4' /proc/asound/cards 2>/dev/null; then printf 'R21_ACTUAL_NATIVE_CARD=0\n'; exit 3; fi
printf 'R21_ACTUAL_NATIVE_CARD=1\n'
[ "$(cat /sys/module/flame_cirrus_persist_source/parameters/cal_storage_abi 2>/dev/null)" = 'storage=24,32 read=24 flame=9930x21,9511x22' ] || exit 3
printf 'R21_STORAGE_ABI_MATCH=1\n'
# Read the five exact final public vendor files only, not per-unit persist or
# OEM calibration assets. Full vendor image SHA is independently packaged.
check_vendor() {
    local name path expected actual
    name=$1; path=$2; expected=$3
    [ -f "$path" ] && [ ! -L "$path" ] || { printf 'R21_VENDOR_%s=ABSENT_OR_REDIRECTED\n' "$name"; return 1; }
    actual=$(sha256sum "$path" 2>/dev/null | awk '{print $1}')
    if [ "$actual" != "$expected" ]; then printf 'R21_VENDOR_%s=MISMATCH\n' "$name"; return 1; fi
    printf 'R21_VENDOR_%s=MATCH\n' "$name"
}
check_vendor CIL /vendor/etc/selinux/vendor_sepolicy.cil 4b9fac3cfac5d330bd211f2b4fdfd93399fb1a782eea886e3575cbfcce142039 || exit 3
[ "$(cat /sys/fs/selinux/policy_capabilities/memfd_class 2>/dev/null)" = 1 ] || { echo R21_MEMFD_CLASS=UNCONFIRMED; exit 3; }
echo R21_MEMFD_CLASS=1
check_vendor PRIMARY /vendor/lib/hw/audio.primary.msmnile.so 33c3212c0807231b0133946fb8188bcb4137d885e0976873c1151cd64dabdb66 || exit 3
check_vendor COMPANION /vendor/lib/libflamecirrusspkrprot.so fd99e9a5c328a2bca75504fb66a4b3ecaaf1b02aa7b36659d0ad621d380aec6d || exit 3
check_vendor PLATFORM_XML /vendor/etc/audio_platform_info_flame_native.xml 695465a253e149431170141cfe0db65c3847b3ef63bab9db0dd5b37c3d304f10 || exit 3
check_vendor MIXER_XML /vendor/etc/mixer_paths_flame_native.xml 32900abd7397cc1d82c6bed6c5d4561ac1f6d5ee8ad474c853955f571acfee12 || exit 3
check_vendor POLICY_XML /vendor/etc/audio_policy_configuration.xml e15fb1fb3714721c7e568f48bec6ddace27f4681cab598ff17607f76eda7bb2c || exit 3
# Vendor must still be actual readonly system mount.
awk '$5=="/vendor" {n++; for(i=7;i<=NF;i++)if($i=="-"){if(index("," $6 ",",",ro,") && index("," $(i+3) ",",",ro,"))good++;break}} END{exit (n==1&&good==1)?0:1}' /proc/self/mountinfo || exit 3
printf 'R21_VENDOR_MOUNT_RO=1\nR21_MATCHED_IMAGE_VENDOR=1\n'
'@
function R21-MatchingProof {
    $r=Phone 'R21 exact current kernel/MVM/SMEM and final native vendor identity' $R21MatchingProbe 30 -Required
    if ($r.Out -cnotmatch '(?m)^R21_MATCHED_IMAGE_VENDOR=1\r?$') {throw 'Wrong/incomplete R21 kernel or native vendor. No mount/ARM; do not mix images.'}
    Same-Phone
}

function R21-AssertStorageABI {
    $abi=Scalar 'R21 actual driver calibration storage contract' 'cat /sys/module/flame_cirrus_persist_source/parameters/cal_storage_abi'
    if ($abi -cne 'storage=24,32 read=24 flame=9930x21,9511x22') {
        throw 'This boot does not expose the exact R21 calibration storage contract. Do not arm or modify mounts using the R21 flow on an earlier image.'
    }
}
# Actual stock service identities and relevant init dependency proof.
# No raw init config is exported; only counts for exact known service names.
$R21LifecycleGraphProbe=@'
v=/vendor/etc/init/android.hardware.audio.service.rc
s=/system/etc/init/audioserver.rc
[ -r "$v" ] && [ -r "$s" ] || exit 3
awk '
$1=="service" || $1=="on" { primary=($1=="service" && $2=="vendor.audio-hal" && $3=="/vendor/bin/hw/android.hardware.audio.service"); if(primary) service++ }
primary && $1=="onrestart" && $2=="restart" && $3=="audioserver" { back++ }
END { printf "R21_GRAPH_VENDOR_SERVICE=%d\nR21_GRAPH_VENDOR_RESTARTS_AUDIOSERVER=%d\n",service,back; if(service!=1 || back!=1) exit 3 }' "$v" || exit 3
awk '
$1=="service" || $1=="on" {
    server=($1=="service" && $2=="audioserver" && $3=="/system/bin/audioserver");
    stopped=($1=="on" && $2=="property:init.svc.audioserver=stopped");
    running=($1=="on" && $2=="property:init.svc.audioserver=running");
    if(server) service++;
}
server && $1=="onrestart" && $2=="restart" && $3=="vendor.audio-hal" { restart++ }
stopped && $1=="stop" && $2=="vendor.audio-hal" { stopped_stop++ }
stopped && $1=="start" && $2=="vendor.audio-hal" { stopped_start++ }
running && $1=="start" && $2=="vendor.audio-hal" { running_start++ }
END {
  printf "R21_GRAPH_SYSTEM_SERVICE=%d\nR21_GRAPH_SYSTEM_RESTARTS_HAL=%d\nR21_GRAPH_SYSTEM_STOPPED_STOPS_HAL=%d\nR21_GRAPH_SYSTEM_STOPPED_STARTS_HAL=%d\nR21_GRAPH_SYSTEM_RUNNING_STARTS_HAL=%d\n",service,restart,stopped_stop,stopped_start,running_start;
  if(service!=1 || restart!=1 || stopped_stop!=1 || stopped_start!=1) exit 3
}' "$s" || exit 3
p=$(getprop sys.audio.restart.hal)
case "$p" in ''|0) printf 'R21_GRAPH_RESTART_PROPERTY_IDLE=1\n';; *) printf 'R21_GRAPH_RESTART_PROPERTY_IDLE=0\n'; exit 3;; esac
'@
$R21AudioserverProbe=@'
state=$(getprop init.svc.audioserver)
printf 'R21_AUDIOSERVER_INIT=%s\n' "$state"
ids=$(pidof audioserver 2>/dev/null)
rc=$?
case "$rc" in 0) [ -n "$ids" ] || exit 4;; 1) [ -z "$ids" ] || exit 4;; *) exit 4;; esac
all=$(ps -AZ 2>/dev/null) || exit 4
[ -n "$all" ] || exit 4
cross=$(printf '%s\n' "$all" | awk '$NF=="audioserver" && $3 ~ /^[0-9]+$/ {print $3}' | sort -u)
actual=$(printf '%s\n' $ids | grep -E '^[0-9]+$' | sort -u)
[ "$cross" = "$actual" ] || exit 4
set -- $ids
printf 'R21_AUDIOSERVER_PID_COUNT=%s\n' "$#"
if [ "$#" = 1 ]; then
    p=$1
    case "$p" in ''|*[!0-9]*) exit 4;; esac
    domain=$(tr -d '\000' <"/proc/$p/attr/current" 2>/dev/null) || exit 4
    exe=$(readlink "/proc/$p/exe" 2>/dev/null) || exit 4
    good=0
    if [ "$exe" = /system/bin/audioserver ]; then
        case "$domain" in u:r:audioserver:s0|u:r:audioserver:s0:*) good=1;; esac
    fi
    printf 'R21_AUDIOSERVER_PID=%s\nR21_AUDIOSERVER_NORMAL_IDENTITY=%s\n' "$p" "$good"
fi
'@
function R21-AudioserverIdentity {
    $r=Phone 'R21 actual audioserver init state, process, identity' $R21AudioserverProbe 12 -Required
    $stateRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R21_AUDIOSERVER_INIT=[a-z]+$'})
    $countRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R21_AUDIOSERVER_PID_COUNT=\d+$'})
    if ($stateRows.Count -ne 1 -or $countRows.Count -ne 1) {throw 'Actual audioserver state unknown.'}
    $count=[int]$countRows[0].Substring('R21_AUDIOSERVER_PID_COUNT='.Length)
    $idRows=@($r.Out -split '\r?\n' | Where-Object {$_ -cmatch '^R21_AUDIOSERVER_PID=[1-9][0-9]*$'})
    $pidValue=if ($idRows.Count -eq 1) {[int]$idRows[0].Substring('R21_AUDIOSERVER_PID='.Length)} else {0}
    $normal=($r.Out -cmatch '(?m)^R21_AUDIOSERVER_NORMAL_IDENTITY=1\r?$')
    return [pscustomobject]@{State=$stateRows[0].Substring('R21_AUDIOSERVER_INIT='.Length); Count=$count; ProcessId=$pidValue; Normal=$normal}
}
function R21-IsRunning($Value) {
    return ($Value.State -ceq 'running' -and $Value.Count -eq 1 -and $Value.Normal -and $Value.ProcessId -gt 0)
}
function R21-IsStopped($Value) {
    return ($Value.State -ceq 'stopped' -and $Value.Count -eq 0)
}
function R21-GraphCheck {
    $r=Phone 'R21 actual stock init reciprocal audio service lifecycle' $R21LifecycleGraphProbe 15 -Required
    foreach($name in @('VENDOR_SERVICE','VENDOR_RESTARTS_AUDIOSERVER','SYSTEM_SERVICE','SYSTEM_RESTARTS_HAL','SYSTEM_STOPPED_STOPS_HAL','SYSTEM_STOPPED_STARTS_HAL','RESTART_PROPERTY_IDLE')) {
        if ($r.Out -cnotmatch ('(?m)^R21_GRAPH_'+$name+'=1\r?$')) {
            throw 'Actual stock init service dependency not established; no lifecycle operation.'
        }
    }
}
function R21-RestartPropertyIdle {
    $p=Scalar 'R21 actual audio restart property' 'getprop sys.audio.restart.hal'
    if ($p -cne '' -and $p -cne '0') {throw 'Existing framework HAL restart property active; do not force or continue.'}
}
function R21-AssertNoOldRemoteEvidence {
    # Authoritative unarmed on the same boot (irreversible kernel state) is
    # the proof. A current or prior actual remote marker is an additional
    # contradiction and stops, never infer safety from a blank trace alone.
    $safe=Read-CurrentSafeLive
    if ($safe -match '(?im)Flame normal HAL postboot (armed|attempt consumed)|Flame AVCS R14 (MAP|REGISTER|UNMAP) ACK|Flame AVCS R14 local release complete|Flame normal HAL type39 V3 step=[0-9]+ ret=0 stage=3|Flame CAL mapped extent class=') {
        throw 'Actual pre-existing arm or remote registration evidence contradicts fresh normal lifecycle. No recovery.'
    }
    if ((R21-State) -cne 'unarmed') {throw 'Kernel not genuinely unarmed: no repeat.'}
}
function R21-CreateAttemptLock {
    Same-Phone
    R21-LiveCheck
    R21-AssertNoOldRemoteEvidence
    $path=Join-Path $PSScriptRoot ('Flame-R21-HAL-init-'+$script:bootId+'.attempt')
    $file=$null
    try {
        $file=[IO.FileStream]::new($path,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        $bytes=[Text.Encoding]::UTF8.GetBytes((Get-Date -Format o)+' boot='+$script:bootId+' serial='+$Serial+' R21 fresh lifecycle no retry')
        $file.Write($bytes,0,$bytes.Length);$file.Flush($true);$script:attempted=$true
        Mark ('R21_FRESH_BOOT_ATTEMPT_RECORDED='+$script:bootId)
    }catch{throw 'R21 fresh lifecycle already attempted or marker cannot be safely written. No repeat.'}
    finally{if($file){$file.Dispose()}}
}
function R21-SettledAfterAudioserverStop {
    # Stock init's stopped-property action stop/starts primary HAL. Do not
    # mistake this expected automatic cycle for a new user-triggered attempt.
    $timer=[Diagnostics.Stopwatch]::StartNew();$streak=0;$last=''
    while ($timer.Elapsed.TotalSeconds -lt 25) {
        R21-LiveCheck
        if ((R21-State) -cne 'unarmed') {throw 'Unexpected arm during pre-arm lifecycle.'}
        $a=R21-AudioserverIdentity; $h=R21-HalIdentity
        if ((R21-IsStopped $a) -and ((R21-IsRunning $h) -or (R21-IsStopped $h))) {
            $key=$h.State+':'+$h.ProcessId
            if ($key -ceq $last) {$streak++} else {$last=$key;$streak=1}
            if ($streak -ge 3) {
                Mark ('R21_AUDIOSERVER_STOPPED_HAL_SETTLED=1 primary_state='+$h.State+' pid='+$h.ProcessId)
                return $h
            }
        } else {$streak=0;$last=''}
        Start-Sleep -Seconds 1
    }
    throw 'Audioserver/automatic HAL property cycle did not become genuinely stable. Do not arm.'
}
function R21-WaitBothStopped {
    $timer=[Diagnostics.Stopwatch]::StartNew();$streak=0
    while ($timer.Elapsed.TotalSeconds -lt 20) {
        R21-LiveCheck
        if ((R21-State) -cne 'unarmed') {throw 'Unexpected arm during stop proof.'}
        $h=R21-HalIdentity;$a=R21-AudioserverIdentity
        if ((R21-IsStopped $h) -and (R21-IsStopped $a)) {$streak++} else {$streak=0}
        if ($streak -ge 3) {Mark 'R21_BOTH_STABLY_STOPPED=1 (three observations)';return}
        Start-Sleep -Seconds 1
    }
    throw 'Both original audio services did not remain genuinely stopped. No arm; do not repeat stop.'
}
function R21-GeneralArmGuard {
    # Last check in the SAME device shell as the sole write. The kernel still
    # independently enforces root/uptime/atomic one-shot/current source.
    $guard=@'
[ "$(getenforce)" = Enforcing ] && [ "$(getprop sys.boot_completed)" = 1 ] && [ "$(getprop ro.product.device)" = flame ] && [ "$(getprop ro.boot.slot_suffix)" = _b ] && [ "$(cat /proc/sys/kernel/random/boot_id)" = '@BOOT@' ] || exit 3
[ "$(cat /sys/module/flame_cirrus_persist_source/parameters/cal_storage_abi)" = 'storage=24,32 read=24 flame=9930x21,9511x22' ] || exit 3
[ "$(cat /sys/module/flame_q6mvm_version/parameters/cvd_wire_abi 2>/dev/null)" = 'oem=0181/36/4/00011379' ] || exit 3
[ "$(cat /sys/module/flame_avcs_v3_transaction/parameters/reply_wire_abi 2>/dev/null)" = 'oem-v1/32;core=36/4,40/8;adm=40/8' ] || exit 3
[ "$(cat /sys/module/flame_core_calibration_dma/parameters/cal_window_abi 2>/dev/null)" = 'stock-mask=29;start=0x10000000;end=0x1fffefff' ] || exit 3
[ "$(getprop init.svc.audioserver)" = stopped ] && [ "$(getprop init.svc.vendor.audio-hal)" = stopped ] || exit 3
absent() {
    local out rc all
    out=$(pidof "$1" 2>/dev/null); rc=$?
    [ "$rc" = 1 ] && [ -z "$out" ] || return 1
    all=$(ps -AZ 2>/dev/null) || return 1
    [ -n "$all" ] || return 1
    printf '%s\n' "$all" | awk -v n="$1" '$NF==n {found++} END {exit found?1:0}'
}
absent audioserver && absent android.hardware.audio.service || exit 3
case "$(getprop sys.audio.restart.hal)" in ''|0) :;; *) exit 3;; esac
[ "$(cat /sys/module/flame_audio_owner/parameters/normal_init)" = unarmed ] || exit 3
printf 'arm\n' > /sys/module/flame_audio_owner/parameters/normal_init
'@
    return $guard.Replace('@BOOT@',$script:bootId)
}
function R21-WaitNewPrimary([int[]]$OldPids) {
    $timer=[Diagnostics.Stopwatch]::StartNew();$streak=0;$last=0
    while ($timer.Elapsed.TotalSeconds -lt 20) {
        R21-LiveCheck
        $h=R21-HalIdentity;$a=R21-AudioserverIdentity
        $state=R21-State
        if ($state -cne 'armed' -and $state -cne 'consumed') {throw 'Unexpected kernel state after arm; no repeat.'}
        if ((R21-IsRunning $h) -and $OldPids -notcontains $h.ProcessId -and ((R21-IsStopped $a) -or (R21-IsRunning $a))) {
            if ($last -ne 0 -and $last -ne $h.ProcessId) {throw 'New primary HAL PID changed after arm; no retry.'}
            $last=$h.ProcessId;$streak++
            if ($streak -ge 2) {return $h}
        } else {
            if ($last -ne 0) {throw 'Confirmed new primary HAL no longer running; no retry.'}
            $streak=0
        }
        Start-Sleep -Seconds 1
    }
    throw 'Genuine new primary HAL did not become stable after one ordinary start. No retry.'
}
function R21-RestorePreArmServices {
    # Restore original service availability only for positively known
    # pre-ARM failure. This cannot repeat an ARM/remote action.
    if (!$script:lifecycleTouched -or $script:armIssued) {return}
    try {
        Same-Phone
        if ((R21-State) -cne 'unarmed') {throw 'Kernel no longer unarmed; no guessed restore.'}
        $a=R21-AudioserverIdentity; $h=R21-HalIdentity
        if ((!(R21-IsStopped $a) -and !(R21-IsRunning $a)) -or (!(R21-IsStopped $h) -and !(R21-IsRunning $h))) {
            throw 'Original audio service state uncertain; no guessed restore.'
        }
        if (R21-IsStopped $h) {
            [void](Phone 'RESTORE_PRE_ARM ordinary init start vendor.audio-hal (once if stopped)' 'setprop ctl.start vendor.audio-hal' 12 -Required)
        } elseif (!(R21-IsRunning $h)) {Mark 'PRE_ARM_RESTORE_HAL_STATE_UNKNOWN: no guessed command.'}
        Same-Phone
        if ((R21-State) -cne 'unarmed') {throw 'Kernel no longer unarmed during restore.'}
        $a=R21-AudioserverIdentity
        if (R21-IsStopped $a) {
            [void](Phone 'RESTORE_PRE_ARM ordinary init start audioserver (once if stopped)' 'setprop ctl.start audioserver' 12 -Required)
        } elseif (!(R21-IsRunning $a)) {Mark 'PRE_ARM_RESTORE_AUDIOSERVER_STATE_UNKNOWN: no guessed command.'}
        $timer=[Diagnostics.Stopwatch]::StartNew()
        while ($timer.Elapsed.TotalSeconds -lt 12) {
            $a=R21-AudioserverIdentity;$h=R21-HalIdentity
            if ((R21-IsRunning $a) -and (R21-IsRunning $h) -and (R21-State) -ceq 'unarmed') {
                Mark 'PRE_ARM_ORIGINAL_SERVICES_RESTORED=1';return
            }
            Start-Sleep -Seconds 1
        }
        Mark 'PRE_ARM_ORIGINAL_SERVICES_RESTORE_UNCONFIRMED: preserve logs; no repeat.'
    } catch {Mark ('PRE_ARM_RESTORE_STOP '+$_.Exception.Message)}
}
function Start-NormalHalOnce {
    Same-Phone
    R21-MatchingProof
    R21-AssertStorageABI
    R21-LiveCheck
    R21-UptimeCheck
    R21-AssertNoOldRemoteEvidence
    R21-RprocCheck
    R21-GraphCheck
    $old=R21-HalIdentity;$oldAudio=R21-AudioserverIdentity
    if (!(R21-IsRunning $old) -or !(R21-IsRunning $oldAudio)) {throw 'Both actual original normal audio services must be positively running first.'}
    R21-StorageProof
    R21-LiveCheck
    R21-AssertNoOldRemoteEvidence
    R21-RestartPropertyIdle
    $check=R21-HalIdentity;$checkAudio=R21-AudioserverIdentity
    if (!(R21-IsRunning $check) -or $check.ProcessId -ne $old.ProcessId -or !(R21-IsRunning $checkAudio) -or $checkAudio.ProcessId -ne $oldAudio.ProcessId) {
        throw 'Original normal audio service identities changed during preflight; no mutation.'
    }
    R21-CreateAttemptLock
    $script:lifecycleTouched=$true
    Mark 'Ordinary audioserver stop first: allow stock automatic HAL service cycle while kernel remains unarmed.'
    [void](Phone 'R21 ordinary init ctl.stop audioserver exactly once' 'setprop ctl.stop audioserver' 12 -Required)
    $settled=R21-SettledAfterAudioserverStop
    if (R21-IsRunning $settled) {
        # Verify the currently settled actual HAL namespace and identity,
        # not the now obsolete original process which init may have cycled.
        R21-StorageProof
        R21-LiveCheck
        R21-AssertNoOldRemoteEvidence
        $a=R21-AudioserverIdentity;$h=R21-HalIdentity
        if (!(R21-IsStopped $a) -or !(R21-IsRunning $h) -or $h.ProcessId -ne $settled.ProcessId) {throw 'Stock HAL did not remain settled after audioserver stop; no further stop/arm.'}
        R21-RestartPropertyIdle
        [void](Phone 'R21 ordinary init ctl.stop primary HAL exactly once' 'setprop ctl.stop vendor.audio-hal' 12 -Required)
    } else {Mark 'R21_PRIMARY_HAL_ALREADY_STOPPED=1 no duplicate stop'}
    R21-WaitBothStopped
    Same-Phone
    R21-RprocCheck
    R21-RestartPropertyIdle
    R21-AssertNoOldRemoteEvidence
    R21-LiveCheck
    $beforeArm=Read-CurrentSafeLive
    if ($beforeArm -cnotmatch '(?m)^SAFE_KERNEL_FILTER_ACTIVE\r?$') {throw 'Current live trace unreadable; no arm.'}
    $script:armOffset=$beforeArm.Length
    $nativeBefore=Read-NativeCurrent
    if($nativeBefore -cnotmatch '(?m)^SAFE_NATIVE_HAL_FILTER_ACTIVE\r?$'){throw 'Actual native live trace unreadable; no ARM.'}
    $script:nativeArmOffset=$nativeBefore.Length
    $script:armIssued=$true
    Mark 'Both actual services proved stopped. Sole guarded same-device shell ARM write follows.'
    [void](Phone 'R21 one sanctioned arm write' (R21-GeneralArmGuard) 12 -Required)
    $state=R21-State
    if ($state -cne 'armed' -and $state -cne 'consumed') {throw 'Authoritative kernel state not armed/consumed after explicit write; no retries.'}
    $h=R21-HalIdentity
    $oldPids=@($old.ProcessId)
    if ($settled.ProcessId -gt 0) {$oldPids+=@($settled.ProcessId)}
    if (R21-IsStopped $h) {
        [void](Phone 'R21 ordinary init ctl.start primary HAL exactly once' 'setprop ctl.start vendor.audio-hal' 12 -Required)
    } elseif ((R21-IsRunning $h) -and $oldPids -notcontains $h.ProcessId) {
        Mark 'R21 genuine new primary auto-started after ARM; no duplicate start.'
    } else {throw 'Primary HAL state after ARM is not known stopped or genuinely fresh; no guessed start.'}
    $newHal=R21-WaitNewPrimary $oldPids
    $script:nativePid=$newHal.ProcessId
    Mark ('R21_NEW_PRIMARY_HAL=1 new_pid='+$newHal.ProcessId)
    # Do not require consumed yet: normal HIDL DevicesFactory opens the actual
    # hardware device when its ordinary audioserver client requests it.
    R21-StorageProof
    R21-LiveCheck
    $h=R21-HalIdentity
    if (!(R21-IsRunning $h) -or $h.ProcessId -ne $newHal.ProcessId) {throw 'New primary HAL changed while verifying its actual source; no start/retry.'}
    $a=R21-AudioserverIdentity
    if (R21-IsStopped $a) {
        [void](Phone 'R21 ordinary init ctl.start audioserver exactly once' 'setprop ctl.start audioserver' 12 -Required)
    } elseif ((R21-IsRunning $a) -and $a.ProcessId -ne $oldAudio.ProcessId) {
        Mark 'R21 genuine new audioserver already started normally; no duplicate start.'
    } else {throw 'Audioserver state after primary start not known stopped or genuinely fresh; no guessed start.'}
    $timer=[Diagnostics.Stopwatch]::StartNew();$confirmed=$false;$stableAudio=0
    while ($timer.Elapsed.TotalSeconds -lt 55) {
        R21-LiveCheck
        $h=R21-HalIdentity;$a=R21-AudioserverIdentity;$state=R21-State
        if (!(R21-IsRunning $h) -or $h.ProcessId -ne $newHal.ProcessId) {throw 'New primary HAL restarted/changed after audioserver startup; no retry.'}
        if (R21-IsRunning $a) {
            if ($a.ProcessId -eq $oldAudio.ProcessId -or ($stableAudio -ne 0 -and $stableAudio -ne $a.ProcessId)) {throw 'Audioserver did not remain a genuine fresh process; no retry.'}
            $stableAudio=$a.ProcessId
            if ($state -ceq 'consumed') {$confirmed=$true;break}
        } elseif ($stableAudio -ne 0) {throw 'Observed new audioserver subsequently stopped; no retry.'}
        if ($state -cne 'armed' -and $state -cne 'consumed') {throw 'Unexpected post-arm state, no retry.'}
        Start-Sleep -Seconds 1
    }
    if (!$confirmed) {throw 'Both genuine new audio services plus consumed admission not observed; no replay/restart.'}
    Mark ('R21_NEW_NORMAL_HAL_CONFIRMED=1 primary_pid='+$newHal.ProcessId+' audioserver_pid='+$stableAudio)
    Same-Phone
    R21-StorageProof
    R21-RprocCheck
    R21-LiveCheck
    $script:expectedPrimaryPid=$newHal.ProcessId
    $script:expectedAudioserverPid=$stableAudio
    $script:halStarted=$true
}
function R21-CheckFreshServices {
    if (!$script:halStarted) {return}
    $h=R21-HalIdentity;$a=R21-AudioserverIdentity
    if (!(R21-IsRunning $h) -or $h.ProcessId -ne $script:expectedPrimaryPid -or
        !(R21-IsRunning $a) -or $a.ProcessId -ne $script:expectedAudioserverPid -or (R21-State) -cne 'consumed') {
        throw 'Actual new audio service identity or consumed state changed during observation. No repeat.'
    }
}
function Wait-NormalRegistration {
    $timer=[Diagnostics.Stopwatch]::StartNew()
    while($timer.Elapsed.TotalSeconds -lt 60){
        R21-LiveCheck
        R21-CheckFreshServices
        $k=Read-CurrentSafeLive
        $n=R21-CurrentNativeEvidence
        if($script:armOffset -ge 0 -and $k.Length -ge $script:armOffset){
            $k=$k.Substring($script:armOffset)
            if($k -cmatch '(?m)Flame CVD matched wire hdr=0x0181 pkt=36 payload=4 opcode=0x00011379\r?$' -and
               $k -match 'Flame CVD MVM GET ACK bytes=31' -and
               $k -match 'Flame AVCS R14 MAP ACK' -and $k -match 'Flame AVCS R14 REGISTER ACK' -and $k -match 'Flame AVCS R14 UNMAP ACK' -and
               $k -match 'Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback' -and
               $k -match 'Flame normal HAL type39 V3 step=53 ret=0 stage=3' -and
               $k -match 'Flame normal native CORE V3 Ready ret=0' -and (R21-RequiredNativeInit $n) -and (R21-Stage5OrderedProof $k)){
                Mark 'R21_NATIVE_INIT_ACTUAL_CVD31_CORE_READY=1; exact genuine OEM wire hdr=0x0181 pkt=36 payload=4 opcode=0x00011379 and native V3 registration proved. No manual mixer GET/set.'
                Mark 'R21_STAGE5_REAL_HAL_STOCK_LOCAL_CHECK_AND_PREPARE=2; actual ordered MAP/REGISTER/UNMAP plus local-release and committed typed V3 ticket; no playback yet.'
                return
            }
        }
        Start-Sleep -Seconds 1
    }
    throw 'Genuine current native CVD/CORE/V3 and complete native HAL initialization evidence not established. No playback prompt or repeat.'
}
# Proof is per actual activation, not a pooled collection of old ACKs.
# No injected playback or mixer operation; both actions are normal user UI.
function R21-MarkerMatches([string]$Text,[string]$Pattern) {
    # Timestamp is mandatory; previous-boot echoes are excluded by the actual AWK.
    return ,([regex]::Matches($Text,('(?m)^\[[ \t0-9.]+\][ \t]+'+$Pattern+'\r?$')))
}
function R21-CompleteSafe([switch]$Boundary) {
    for($i=0;$i -lt 10;$i++) {
        $text=Read-CurrentSafeLive
        if ($text.EndsWith("`n")) {return $text}
        if (!$Boundary) {return $text.Substring(0,$text.LastIndexOf("`n")+1)}
        Start-Sleep -Milliseconds 100
    }
    throw 'Safe live trace has an incomplete line at the observation boundary. No further playback prompt.'
}
# This verifies real current normal-HAL Stage5 only, never repeats a DSP request.
# Two distinct local DMA attach classifications must precede the single consume.
function R21-Stage5OrderedProof([string]$PostArm) {
    $maps=R21-MarkerMatches $PostArm ([regex]::Escape('Flame CAL mapped extent class=stock ret=0; local DMA only'))
    if ($maps.Count -gt 2) {throw 'More than two current genuine local calibration mappings observed; no retry or playback.'}
    if ($maps.Count -lt 2) {return $false}
    $prefix=@('Flame normal HAL postboot armed; no DSP command sent','Flame normal HAL postboot original source metadata ret=0')
    $suffix=@('Flame normal HAL postboot attempt consumed','Flame AVCS R14 MAP ACK','Flame AVCS R14 REGISTER ACK','Flame AVCS R14 UNMAP ACK','Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback','Flame normal HAL type39 V3 step=53 ret=0 stage=3')
    $ordered=@();foreach($literal in $prefix) {
        $m=R21-MarkerMatches $PostArm ([regex]::Escape($literal))
        if ($m.Count -gt 1) {throw 'Repeated actual normal calibration stage observed; no playback.'}
        if ($m.Count -ne 1) {return $false};$ordered+=@($m[0].Index)
    }
    $ordered+=@($maps[0].Index)
    $ready=R21-MarkerMatches $PostArm 'Flame AVCS READY query ret=0 state=0x[1-9a-fA-F][0-9a-fA-F]*'
    $between=@($ready | Where-Object {$_.Index -gt $maps[0].Index -and $_.Index -lt $maps[1].Index})
    if ($between.Count -eq 0) {return $false}
    $ordered+=@($between[0].Index,$maps[1].Index)
    foreach($literal in $suffix) {
        $m=R21-MarkerMatches $PostArm ([regex]::Escape($literal))
        if ($m.Count -gt 1) {throw 'Repeated actual normal CORE transaction stage observed; no playback.'}
        if ($m.Count -ne 1) {return $false};$ordered+=@($m[0].Index)
    }
    $native=R21-MarkerMatches $PostArm ([regex]::Escape('Flame normal native CORE V3 Ready ret=0'))
    if (@($native | Where-Object {$_.Index -gt $ordered[$ordered.Count-1]}).Count -eq 0) {return $false}
    for($i=1;$i -lt $ordered.Count;$i++) {
        if ($ordered[$i] -le $ordered[$i-1]) {throw 'Current Stage5 local/readiness/CORE ACK order contradicted; no playback.'}
    }
    return $true
}

function R21-AssertSingleCore([string]$PostArm) {
    if (!(R21-Stage5OrderedProof $PostArm)) {throw 'Actual Stage5 normal registration proof no longer complete. No further playback.'}
    foreach($literal in @('Flame normal HAL postboot armed; no DSP command sent','Flame normal HAL postboot attempt consumed','Flame AVCS R14 MAP ACK','Flame AVCS R14 REGISTER ACK','Flame AVCS R14 UNMAP ACK','Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback')) {
        if ((R21-MarkerMatches $PostArm ([regex]::Escape($literal))).Count -ne 1) {
            throw 'Genuine single current CORE/arm admission proof missing or duplicated; no second initialization or playback prompt.'
        }
    }
}
function R21-PlaybackPhaseProof([string]$Full,[int]$PhaseStart,[int]$Cycle,[UInt64]$Previous) {
    if ($script:armOffset -lt 0 -or $PhaseStart -lt $script:armOffset -or $Full.Length -lt $PhaseStart) {throw 'Current playback trace cursor invalid; no replay.'}
    $postArm=$Full.Substring($script:armOffset)
    $phase=$Full.Substring($PhaseStart)
    $retire=R21-MarkerMatches $phase 'Flame normal clean standby retired generation=([1-9][0-9]*)'
    $fresh=R21-MarkerMatches $phase 'Flame normal clean standby new generation=([1-9][0-9]*)'
    if ($retire.Count -gt 1 -or $fresh.Count -gt 1) {throw 'Unexpected multiple guard generations during one ordinary playback observation. No further playback.'}
    if ($Cycle -eq 1 -and $fresh.Count -ne 0) {throw 'Unexpected replacement guard on the first activation. No further playback.'}
    if ($Cycle -eq 2 -and $fresh.Count -eq 0) {
        if ($retire.Count -ne 0) {throw 'Second retirement appeared without its actual fresh generation marker.'}
        return $null
    }
    if ($Cycle -eq 2) {
        if ($Previous -eq [UInt64]::MaxValue) {throw 'Guard generation cannot advance.'}
        $generation=[UInt64]::Parse($fresh[0].Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
        if ($generation -ne ($Previous+[UInt64]1)) {throw 'Second guard is not the exact next generation. No further playback.'}
        if ($retire.Count -eq 1 -and $retire[0].Index -lt ($fresh[0].Index+$fresh[0].Length)) {throw 'Second retirement precedes its own fresh generation.'}
    }
    if ($retire.Count -eq 0) {return $null}
    $retiredGeneration=[UInt64]::Parse($retire[0].Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
    if ($Cycle -eq 2 -and $retiredGeneration -ne $generation) {throw 'Second retirement does not belong to the actual new guard generation.'}
    # On cycle 1, genuine per-unit/AFE sources may already be supplied by the
    # new HAL before the user launches media; still require actual unmute and
    # close AFTER that prompt. Cycle 2 clears all activation-specific evidence:
    # no marker from cycle1 or before its exact new guard can count.
    $absoluteRetire=$PhaseStart+$retire[0].Index
    $begin=if ($Cycle -eq 2) {$PhaseStart+$fresh[0].Index+$fresh[0].Length} else {$script:armOffset}
    $proof=$Full.Substring($begin,$absoluteRetire-$begin)
    $eventBegin=if ($Cycle -eq 2) {$begin} else {$PhaseStart}
    $events=$Full.Substring($eventBegin,$absoluteRetire-$eventBegin)
    $needed=@(
        'Flame normal per-unit original Cirrus source accepted',
        'Flame normal AFE RX source verified','Flame normal AFE TX source verified',
        'Flame normal AFE RX topology/common ACK','Flame normal AFE TX topology/common ACK',
        'Flame AFE protected RX group CFG ACK','Flame AFE protected TX group CFG ACK',
        'Flame AFE protected RX group ON ACK','Flame AFE protected TX group ON ACK',
        'Flame AFE protected RX START ACK','Flame AFE protected TX START ACK',
        'Flame normal Cirrus paired config/usecase ACK',
        'Flame normal stock VI report flags/R/Z matches accepted source',
        'Flame normal protected playback health verified',
        'Flame AFE normal RX BE adopted existing START ACK; no new START')
    $missing=@()
    foreach($literal in $needed) {
        if ((R21-MarkerMatches $proof ([regex]::Escape($literal))).Count -lt 1) {$missing+=@($literal)}
    }
    $asm=R21-MarkerMatches $proof 'Flame normal ASM OPEN/FORMAT/PP ACK fe=([0-9]+) session=([1-9][0-9]*) app=(69936|69940)'
    $adm=R21-MarkerMatches $proof 'Flame normal ADM OPEN/MATRIX/PP ACK fe=([0-9]+) session=([1-9][0-9]*) app=(69936|69940)'
    $media=R21-MarkerMatches $proof 'Flame normal media source app=(69936|69940) type=[0-9]+ captured mask=0xf'
    $paired=$false
    foreach($a in $asm) {foreach($d in $adm) {
        if ($a.Index -lt $d.Index -and $a.Groups[1].Value -ceq $d.Groups[1].Value -and $a.Groups[2].Value -ceq $d.Groups[2].Value -and $a.Groups[3].Value -ceq $d.Groups[3].Value) {
            foreach($m in $media) {if ($m.Index -lt $a.Index -and $m.Groups[1].Value -ceq $a.Groups[3].Value) {$paired=$true}}
        }
    }}
    if (!$paired) {$missing+=@('actual matching media source and ASM then ADM ACK on one FE/session/app')}
    $unmute=R21-MarkerMatches $events '(?:Flame protected paired amp unmute readback PASS|Flame SAFE 514 right on left off dual VI readback PASS)'
    $close=R21-MarkerMatches $events ([regex]::Escape('Flame protected paired amp close readback PASS'))
    if ($unmute.Count -lt 1 -or $close.Count -lt 1 -or $close[$close.Count-1].Index -le $unmute[$unmute.Count-1].Index) {$missing+=@('actual post-prompt paired amp unmute then actual close')}
    if ($unmute.Count -gt 0) {
        $afterUnmute=$events.Substring($unmute[$unmute.Count-1].Index)
        foreach($literal in @('Flame AFE normal RX BE released borrow; no STOP','Flame AFE protected RX STOP ACK','Flame AFE protected TX STOP ACK','Flame AFE protected RX group OFF ACK','Flame AFE protected TX group OFF ACK')) {
            if ((R21-MarkerMatches $afterUnmute ([regex]::Escape($literal))).Count -lt 1) {$missing+=@($literal)}
        }
    }
    if ($missing.Count) {throw ('Actual guard retired but per-activation proof incomplete; no replay. Missing: '+($missing -join '; '))}
    # A clean retirement was logged by actual current kernel while all real
    # DSP/AFE/PCM resources and dual amps were verified off. It is software
    # protection evidence, not an acoustic claim.
    return [pscustomobject]@{Generation=$retiredGeneration;RetireEnd=($absoluteRetire+$retire[0].Length);Cycle=$Cycle}
}
function R21-UpdatePeriodEvidence([string]$Text,[hashtable]$Last) {
    # Only actual native playback PCM0 or PCM13, same RUNNING substream on
    # successive observations. hw_ptr is updated on actual DSP WRITE_DONE;
    # no audio sample data read, and no claim if proc status is unavailable.
    $seen=@{};$progress=$false
    $blocks=[regex]::Matches($Text,'(?ms)^PCM_PATH=(/proc/asound/card0/pcm(?:0|13)p/sub0)\r?\n(.*?)(?=^PCM_PATH=|^PCM42_CAPTURE_VISIBLE_SUBSTREAMS=|\z)')
    foreach($block in $blocks) {
        $path=$block.Groups[1].Value;$body=$block.Groups[2].Value
        if ($body -notmatch '(?m)^state[ \t]*:[ \t]*RUNNING\r?$') {continue}
        $matchesPtr=[regex]::Matches($body,'(?m)^hw_ptr[ \t]*:[ \t]*([0-9]+)\r?$')
        if ($matchesPtr.Count -ne 1) {continue}
        $p=[UInt64]::Parse($matchesPtr[0].Groups[1].Value,[Globalization.CultureInfo]::InvariantCulture)
        if ($Last.ContainsKey($path) -and $p -gt $Last[$path]) {$progress=$true}
        $seen[$path]=$p
    }
    $Last.Clear();foreach($path in $seen.Keys){$Last[$path]=$seen[$path]}
    return $progress
}
function R21-ObservePlaybackCycle([int]$Cycle,[UInt64]$Previous,[int]$PreviousEnd) {
    R21-LiveCheck;R21-CheckFreshServices;Same-Phone;R21-RprocCheck
    $before=R21-CompleteSafe -Boundary
    R21-AssertSingleCore ($before.Substring($script:armOffset))
    if ($Cycle -eq 1) {
        $history=$before.Substring($script:armOffset)
        if ($history -match 'Flame normal clean standby (?:retired|new) generation=|Flame protected paired amp unmute readback PASS|Flame SAFE 514 right on left off dual VI readback PASS') {throw 'An unsolicited protected activation occurred before the first user playback; do not start another.'}
    } else {
        if ($PreviousEnd -lt $script:armOffset -or $PreviousEnd -gt $before.Length) {throw 'First clean retirement cursor missing.'}
        if ($before.Substring($PreviousEnd) -match 'Flame normal clean standby (?:retired|new) generation=|Flame protected paired amp unmute readback PASS|Flame SAFE 514 right on left off dual VI readback PASS') {throw 'Another protected activation appeared before the second user playback prompt; do not start another.'}
    }
    $phaseStart=$before.Length
    Mark ('R21_CYCLE_'+$Cycle+'_USER_PROMPT_START=1')
    if ($Cycle -eq 2) { Write-Host 'For cycle 2 use the Settings ringtone preview at LOW volume. Stop it normally.' }
    Write-Host ('PLAYBACK '+$Cycle+'/2: Use local media for 1 or Settings ringtone preview for 2, speaker at low volume, for 15-20 seconds. Then pause/stop and close the player normally; wait for real standby. Do not press Play again until prompted; do not touch mixers/protection. If sound is bad or a fault appears, stop playback.')
    $timer=[Diagnostics.Stopwatch]::StartNew();$lastPtr=@{};$periodProgress=$false
    while($timer.Elapsed.TotalSeconds -lt $ObserveSeconds) {
        R21-LiveCheck;R21-CheckFreshServices
        $all=R21-CompleteSafe
        R21-AssertSingleCore ($all.Substring($script:armOffset))
        $proof=R21-PlaybackPhaseProof $all $phaseStart $Cycle $Previous
        if ($proof) {
            Mark ('R21_CYCLE_'+$Cycle+'_CLEAN_STANDBY_GENERATION='+$proof.Generation)
            Mark ('R21_CYCLE_'+$Cycle+'_PROTECTED_PER_ACTIVATION_PROOF=1')
            if ($periodProgress) {Mark ('R21_CYCLE_'+$Cycle+'_DSP_PERIOD_PROGRESS=OBSERVED')} else {Mark ('R21_CYCLE_'+$Cycle+'_DSP_PERIOD_PROGRESS=UNKNOWN (actual same-running-PCM pointer increase not observed)')}
            # A person's own hearing is separate from the kernel evidence.
            $heard=Read-Host ('Did you actually hear sound from the phone speakers in playback '+$Cycle+'? Enter y if yes, otherwise n')
            if ($heard -cnotmatch '^[yY]$') {Mark ('R21_CYCLE_'+$Cycle+'_OPERATOR_REPORTED_AUDIBLE=NO_OR_UNCONFIRMED');throw 'Software lifecycle proved, but actual audible sound not confirmed. No further playback.'}
            Mark ('R21_CYCLE_'+$Cycle+'_OPERATOR_REPORTED_AUDIBLE=YES')
            R21-LiveCheck;R21-CheckFreshServices;Same-Phone;R21-RprocCheck
            $after=R21-CompleteSafe -Boundary
            R21-AssertSingleCore ($after.Substring($script:armOffset))
            if ($after.Substring($proof.RetireEnd) -match 'Flame normal clean standby (?:retired|new) generation=|Flame protected paired amp unmute readback PASS|Flame SAFE 514 right on left off dual VI readback PASS') {throw 'Unexpected protected activation after clean retirement; no further playback.'}
            return $proof
        }
        $r=Phone ('Cycle '+$Cycle+' live PCM42/playback status counters (no sample data)') $PcmProbe 8
        if ($r.Success -and (R21-UpdatePeriodEvidence $r.Out $lastPtr)) {$periodProgress=$true}
        if (!$r.Success) {$lastPtr.Clear()}
        Start-Sleep -Seconds 1
    }
    if ($periodProgress) {Mark ('R21_CYCLE_'+$Cycle+'_DSP_PERIOD_PROGRESS=OBSERVED')} else {Mark ('R21_CYCLE_'+$Cycle+'_DSP_PERIOD_PROGRESS=UNKNOWN')}
    Write-Host 'Clean standby was not proved. Pause/stop normal playback now, do not repeat or force any control.'
    throw ('Cycle '+$Cycle+' actual guard did not reach complete clean retirement within the observation window. No further playback.')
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
    Mark "R21 normal protected audio observation / serial=$Serial"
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
    R21-MatchingProof
    Start-Live
    Start-NativeLive
    Snapshot 'BEFORE'
    $stockBoot=(Read-CurrentSafeLive) -match 'Flame CAL stock DMA window configured mask29 exact upper cap; no DSP access'
    if ($stockBoot) {Mark 'R21_BOOT_STOCK_CAL_WINDOW_CONFIG_LOG=OBSERVED'} else {Mark 'R21_BOOT_STOCK_CAL_WINDOW_CONFIG_LOG=NOT_OBSERVED (early boot ring may have rotated; exact live local extent proof still mandatory)'}
    if (Has-ObservedFault (Read-CurrentSafeLive)) { throw 'Current-boot actual protection/kernel fault; do not start playback or force a test.' }
    if ($StartNormalHal) {Start-NormalHalOnce}
    Mark 'Observing normal Android audio only; this script does not play, force PCM/feedback, modify mixers, or change protection.'
    if ($ObservePlayback) {
        if (!$script:halStarted) {throw 'Playback requested without a confirmed explicit R21 fresh HAL start; no playback prompt.'}
        if ($ObserveSeconds -lt 45) {throw 'Each ordinary playback observation needs at least 45 seconds to allow normal standby. No playback prompt.'}
        Wait-NormalRegistration
        $one=R21-ObservePlaybackCycle 1 ([UInt64]0) -1
        # Do not stop/start HAL, rearm, run a diagnostic, or generate sound.
        # The ordinary second player activation must establish the exact next
        # clean guard, with new typed protection and actual PCM/feedback.
        $two=R21-ObservePlaybackCycle 2 $one.Generation $one.RetireEnd
        Mark ('R21_TWO_ACTUAL_PROTECTED_CYCLES_RETIRED=1 generations='+$one.Generation+','+$two.Generation)
        Mark 'R21_BOTH_ACTIVATIONS_OPERATOR_REPORTED_AUDIBLE=YES (separate human observation)'
    } else {
        # Default remains passive, no request to generate sound.
        $timer=[Diagnostics.Stopwatch]::StartNew()
        while ($timer.Elapsed.TotalSeconds -lt $ObserveSeconds) {
            [void](Phone 'live PCM42/playback status counters (no sample data)' $PcmProbe 8)
            Start-Sleep -Seconds 2
            R21-LiveCheck
            R21-CheckFreshServices
        }
    }
    Same-Phone
    R21-CheckFreshServices
    Snapshot 'AFTER'
    $script:exitCode=0
    Mark 'PASSIVE_OBSERVATION_COMPLETE: actual matched software evidence and separately reported human hearing; no forced output or fabricated result.'
} catch {
    Mark ('STOP '+$_.Exception.Message)
    if ($ObservePlayback -and $script:halStarted) {Write-Host 'Stop normal playback now if active. Do not force or repeat any test.'}
    if ($script:attempted) {Mark 'R21 corrected lifecycle attempt already recorded for this boot. No second ARM/stop/start/retry. Preserve logs.'}
    R21-RestorePreArmServices
} finally {
    try {Stop-NativeLive} catch {$script:exitCode=1;Mark ('Native observer closure failed: '+$_.Exception.Message)}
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
    if (Test-Path -LiteralPath $nativeOut) {Write-Host ('Share safe allowlisted native live log: '+$nativeOut)}
}
exit $script:exitCode
