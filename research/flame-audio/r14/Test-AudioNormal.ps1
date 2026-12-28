# R14 normal protected audio observer. All device observations are read-only.
# Do not issue custom diagnostic commands, mixer writes, PCM triggers, mute or unmute.
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial='FLAME618',
    [switch]$Root,
    [ValidateRange(10,180)][int]$ObserveSeconds=60,
    [switch]$ObservePlayback
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$stamp=(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+$PID
$report=Join-Path $PSScriptRoot "Flame-NormalAudio-$stamp.txt"
$liveOut=Join-Path $PSScriptRoot "Flame-NormalAudio-$stamp-live.log"
$liveErr=Join-Path $PSScriptRoot "Flame-NormalAudio-$stamp-live.stderr.log"
$script:bootId=''
$script:restore=$false
$script:live=$null
$script:exitCode=1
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
    if (match($0, /(Flame normal HAL type39 V3 step=[0-9]+ ret=-?[0-9]+ stage=[0-9]+|Flame AVCS R14 (MAP|REGISTER|UNMAP) ACK|Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback|Flame AVCS R14 STOP step=[0-9]+ ret=-?[0-9]+; no retry or guessed cleanup|Flame AVCS READY query ret=-?[0-9]+ state=0x[0-9a-fA-F]+|Flame normal per-unit original Cirrus source accepted|Flame normal media source app=(69936|69940) type=[0-9]+ captured mask=0x[0-9a-fA-F]+|Flame normal AFE (RX|TX) source verified|Flame normal AFE (RX|TX) topology\/common ACK|Flame AFE protected (TX|RX) group (CFG|ON|OFF) ACK|Flame AFE protected (TX|RX) (START|STOP) ACK|Flame normal Cirrus paired config\/usecase ACK|Flame normal stock VI report flags\/R\/Z matches accepted source|Flame normal protected playback health verified|Flame AFE normal RX BE adopted existing START ACK; no new START|Flame AFE normal RX BE released borrow; no STOP|Flame normal ASM OPEN\/FORMAT\/PP ACK fe=[0-9]+ session=[0-9]+ app=(69936|69940)|Flame normal ADM OPEN\/MATRIX\/PP ACK fe=[0-9]+ session=[0-9]+ app=(69936|69940)|Flame protected paired amp unmute readback PASS|Flame protected paired amp close readback PASS|Flame protected paired amp (open|health) failed=-?[0-9]+ close=-?[0-9]+\/-?[0-9]+|Flame protected paired amp close failed=-?[0-9]+|Flame VI normal output closure failed: -?[0-9]+|Flame physical output closure failed: -?[0-9]+|Flame protection latched; output kept off [(]IRQ I\/O -?[0-9]+[)])$/)) {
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
n42=0
for dir in /proc/asound/card*/pcm42c/sub* /proc/asound/card*/pcm*p/sub*; do
    [ -d "$dir" ] || continue
    case "$dir" in */pcm42c/sub*) n42=$((n42+1));; esac
    printf 'PCM_PATH=%s\n' "$dir"
    if [ -r "$dir/status" ]; then
        awk '/^(state|hw_ptr|appl_ptr)[[:space:]]*:/ { print }' "$dir/status"
        # "closed" or "disconnected" without a state field is meaningful.
        grep -Ex 'closed|disconnected' "$dir/status" 2>/dev/null || true
    else
        printf 'PCM_STATUS=unavailable\n'
    fi
    if [ -r "$dir/hw_params" ]; then
        awk '/^(access|format|channels|rate|period_size|buffer_size)[[:space:]]*:/ { print }' "$dir/hw_params"
    fi
done
printf 'PCM42_CAPTURE_NODE_COUNT=%s\n' "$n42"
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
    return [System.IO.FileStream]::new($Name,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read,4096,[IO.FileOptions]::WriteThrough)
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
        Start-Sleep -Milliseconds 1000
        if ($p.HasExited) { throw 'Live allowlisted observer exited.' }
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
        [void]$script:live.OutTask.Wait(3000)
        [void]$script:live.ErrTask.Wait(3000)
    } catch { Mark ('Observer ended: '+$_.Exception.Message) }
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
function Read-CurrentSafeLive {
    if (!(Test-Path -LiteralPath $liveOut -PathType Leaf)) { return '' }
    $f=$null; $reader=$null
    try {
        $f=[IO.File]::Open($liveOut,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
        $reader=New-Object IO.StreamReader($f)
        return $reader.ReadToEnd()
    } catch { return '' }
    finally {
        if ($reader) { $reader.Dispose() }
        elseif ($f) { $f.Dispose() }
    }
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
}
try {
    Mark "R14 normal protected audio passive observation / serial=$Serial"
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
    Start-Live
    Snapshot 'BEFORE'
    if (Has-ObservedFault (Read-CurrentSafeLive)) { throw 'Current-boot actual protection/kernel fault; do not start playback or force a test.' }
    Mark 'Observing normal Android audio only; this script does not play, force PCM/feedback, modify mixers, or change protection.'
    if ($ObservePlayback) {
        Write-Host 'Now use the normal Android player at low volume for 20-30 seconds, then pause. Stop on any fault or refusal. Never force a mixer, protection or unmute setting. This script only observes.'
    }
    $timer=[Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt $ObserveSeconds) {
        [void](Phone 'live PCM42/playback status counters (no sample data)' $PcmProbe 8)
        Start-Sleep -Seconds 2
        if ($script:live.Process.HasExited) {throw 'Live observer exited; STOP, leave actual state.'}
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
} finally {
    try {Stop-Live} catch {$script:exitCode=1;Mark ('Observer closure failed: '+$_.Exception.Message)}
    if (Test-Path -LiteralPath $liveOut) {
        try { Summarize-SafeEvidence ([IO.File]::ReadAllText($liveOut)) }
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
