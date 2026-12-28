# Windows PowerShell 5.1+. Metadata-only original persist preparation.
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial='FLAME618',
    [switch]$Root,
    [switch]$PrepareReadonlyPersist
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$stamp=(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+$PID
$report=Join-Path $PSScriptRoot "Flame-Persist-$stamp.txt"
$script:bootId=''
$script:restore=$false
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

# This script NEVER reads audio.cal content, hashes, or copies it.
# A normal existing Android RO mount is accepted. Any new mount must be
# exact original partition (ro=1) into stock path, under existing Android
# permissions/mount namespace. No policy or physical protection changes.
$PersistProbe = @'
target=/mnt/vendor/persist
cal="$target/audio/audio.cal"
stop() { printf 'PERSIST_STOP=%s\n' "$1"; exit "${2:-3}"; }
is_block() { [ -b "$1" ]; }
get_label() { ls -ldZ "$1"; }
dev=
for alias in /dev/block/platform/soc/1d84000.ufshc/by-name/persist /dev/block/bootdevice/by-name/persist; do
    [ -e "$alias" ] || continue
    resolved=$(readlink -f "$alias") || stop "by-name resolution unavailable"
    [ -n "$resolved" ] && is_block "$resolved" || stop "resolved persist is not a block device"
    if [ -n "$dev" ] && [ "$dev" != "$resolved" ]; then
        stop "stock aliases disagree; no mount"
    fi
    dev=$resolved
done
[ -n "$dev" ] || stop "original persist by-name device unavailable"
printf '%s\n' "$dev" | grep -Eq '^/dev/block/sd[a-z]+[0-9]+$' || stop "not exact UFS GPT child"
block=${dev##*/}
[ -r "/sys/class/block/$block/uevent" ] || stop "GPT metadata inaccessible"
count=$(grep -c '^PARTNAME=persist$' "/sys/class/block/$block/uevent")
[ "$count" = 1 ] || stop "actual GPT PARTNAME not uniquely persist"
ro=$(cat "/sys/class/block/$block/ro" 2>/dev/null) || stop "block RO state inaccessible"
[ "$ro" = 1 ] || stop "original persist physical RO lock is not proven"
major=$(cat "/sys/class/block/$block/dev" 2>/dev/null) || stop "block identity inaccessible"
printf '%s\n' "$major" | grep -Eq '^[0-9]+:[0-9]+$' || stop "invalid actual block identity"
printf 'PERSIST_GPT_MATCH=1\nPERSIST_BLOCK_RO=1\nPERSIST_BLOCK=%s\n' "$dev"
[ "$(getenforce)" = Enforcing ] || stop "SELinux not Enforcing"
[ -d "$target" ] && [ ! -L "$target" ] &&
    [ "$(readlink -f "$target")" = "$target" ] || stop "original Android mountpoint missing/not exact"
[ -L /persist ] && [ "$(readlink -f /persist)" = "$target" ] || stop "original stock /persist symlink unavailable"
mount_state() {
    [ -r "$1" ] || { printf 'unavailable\n'; return; }
    parsed=$(awk -v target="$target" -v dev="$major" '
      function opt(list, name) { return index("," list ",", "," name ",") > 0 }
      NF>=10 { records++ }
      $5 == target {
        seen++;
        for (i=7;i<=NF;i++) if ($i=="-") {
          if ($3==dev && $4=="/" && $(i+1)=="ext4" &&
              opt($6,"ro") && opt($6,"nosuid") && opt($6,"nodev") &&
              opt($6,"noexec") && opt($6,"noatime") && opt($(i+3),"ro"))
            valid++;
          break;
        }
      }
      END {
        if (!records) print "unavailable";
        else if (!seen) print "absent";
        else if (seen==1 && valid==1) print "valid";
        else print "invalid";
      }' "$1") || { printf 'unavailable\n'; return; }
    printf '%s\n' "$parsed"
}
other_mount() {
    [ -r "$1" ] || return 2
    n=$(awk -v target="$target" -v dev="$major" '
        NF>=10 { records++ }
        $3==dev && $5!=target { count++ }
        END { if (records) print count+0; else print "unknown" }' "$1") || return 2
    case "$n" in
        0) return 1 ;;
        ''|*[!0-9]*) return 2 ;;
        *) return 0 ;;
    esac
}
# Confirm actual normal audio HAL process via its existing executable and
# SELinux domain. No enumeration of private files or unrelated process data.
hal=
ids=$({ pidof android.hardware.audio.service 2>/dev/null || true; pidof vendor.audio-hal 2>/dev/null || true; } | tr ' ' '\n' | grep -E '^[0-9]+$' | sort -u)
for pid in $ids; do
    [ -r "/proc/$pid/attr/current" ] || continue
    domain=$(tr -d '\000' <"/proc/$pid/attr/current")
    case "$domain" in
        u:r:hal_audio_default:s0*)
            [ -z "$hal" ] || stop "multiple genuine audio HAL processes; cannot prove target"
            hal=$pid ;;
    esac
done
self_state=$(mount_state /proc/self/mountinfo)
init_state=$(mount_state /proc/1/mountinfo)
printf 'PERSIST_SELF_MOUNT=%s\nPERSIST_INIT_MOUNT=%s\n' "$self_state" "$init_state"
[ -n "$hal" ] || stop "genuine audio HAL namespace not visible" 2
hal_file="/proc/$hal/mountinfo"
hal_state=$(mount_state "$hal_file")
printf 'PERSIST_HAL_MOUNT=%s\n' "$hal_state"
case "$self_state:$init_state:$hal_state" in
    valid:valid:valid) printf 'PERSIST_MOUNT_ALREADY_VALID=1\n' ;;
    absent:absent:absent)
        [ "$prepare" = 1 ] || stop "original persist absent; passive only; no mount attempted" 2
        # No alternative namespace entry, remount or bind workaround.
        # This newly authorized normal mount may proceed only if the shell,
        # Android init and actual HAL share the exact existing namespace.
        self_ns=$(readlink /proc/self/ns/mnt 2>/dev/null) || stop "caller mount namespace unavailable"
        init_ns=$(readlink /proc/1/ns/mnt 2>/dev/null) || stop "init mount namespace unavailable"
        hal_ns=$(readlink "/proc/$hal/ns/mnt" 2>/dev/null) || stop "HAL mount namespace unavailable"
        [ -n "$self_ns" ] && [ "$self_ns" = "$init_ns" ] &&
            [ "$self_ns" = "$hal_ns" ] || stop "ordinary ADB shell cannot prove same init/HAL mount namespace; no mount"
        for mf in /proc/self/mountinfo /proc/1/mountinfo "$hal_file"; do
            other_mount "$mf"
            rc=$?
            case "$rc" in
                0) stop "original persist already mounted elsewhere; no mount" ;;
                1) : ;;
                *) stop "cannot rule out alternate persist mount" ;;
            esac
        done
        listing=$(ls -A "$target" 2>/dev/null) || stop "original mountpoint inaccessible"
        [ -z "$listing" ] || stop "original mountpoint is nonempty; do not shadow existing data"
        [ "$(cat "/sys/class/block/$block/ro" 2>/dev/null)" = 1 ] || stop "physical RO lock changed"
        # One ordinary mount operation, strictly read-only with ext4 journal
        # replay disabled. Existing SELinux and Android permissions decide
        # if this is allowed; never force or try any substitute target.
        printf 'PERSIST_ORDINARY_RO_MOUNT_ATTEMPT=1\n'
        mount -t ext4 -o ro,noload,nosuid,nodev,noexec,noatime "$dev" "$target" ||
            stop "ordinary read-only mount rejected by current system; no bypass/retry" 4
        ;;
    *) stop "existing mount is invalid, differently visible, or unreadable; no change" 3 ;;
esac
[ "$(getenforce)" = Enforcing ] || stop "SELinux changed unexpectedly"
[ "$(cat "/sys/class/block/$block/ro" 2>/dev/null)" = 1 ] || stop "physical RO invariant not proven after check"
self_state=$(mount_state /proc/self/mountinfo)
init_state=$(mount_state /proc/1/mountinfo)
hal_state=$(mount_state "$hal_file")
printf 'PERSIST_SELF_MOUNT_FINAL=%s\nPERSIST_INIT_MOUNT_FINAL=%s\nPERSIST_HAL_MOUNT_FINAL=%s\n' "$self_state" "$init_state" "$hal_state"
[ "$self_state:$init_state:$hal_state" = valid:valid:valid ] ||
    stop "exact original read-only mount not visible in all required namespaces; no playback authorization"
# Metadata only: no opening or reading the 24-byte calibration content.
[ -f "$cal" ] && [ ! -L "$cal" ] && [ "$(readlink -f "$cal")" = "$cal" ] ||
    stop "original same-device calibration regular file missing or redirected"
size=$(stat -c %s "$cal" 2>/dev/null) || stop "calibration metadata size unavailable"
[ "$size" = 24 ] || stop "actual calibration metadata size not 24 bytes"
label=$(get_label "$cal" 2>/dev/null) || stop "original calibration label unavailable"
printf '%s\n' "$label" | grep -Eq '(^|[[:space:]])u:object_r:persist_audio_file:s0([[:space:]]|$)' ||
    stop "original calibration SELinux label mismatch"
printf 'PERSIST_CAL_REGULAR=1\nPERSIST_CAL_SIZE24=1\nPERSIST_CAL_LABEL_OK=1\nPERSIST_READONLY_SOURCE_METADATA_OK=1\n'
printf 'No calibration bytes were read or exported; only actual kernel provider may validate original source.\n'
'@
try {
    Mark "Pixel 4 original persist metadata verification; target=$Serial"
    if (Test-Path -LiteralPath '.\adb.exe' -PathType Leaf) {
        $script:adb=(Resolve-Path -LiteralPath '.\adb.exe').Path
    } else {
        $script:adb=(Get-Command adb.exe -CommandType Application -ErrorAction Stop).Source
    }
    $devices=Adb -Arguments @('devices','-l') -Required
    $rows=@($devices.Out -split '\r?\n' | Where-Object { $_ -cmatch ('^'+[regex]::Escape($Serial)+'\s') })
    if ($rows.Count -ne 1 -or $rows[0] -cnotmatch ('^'+[regex]::Escape($Serial)+'\s+device(?:\s|$)')) { throw 'Exact device serial is not authorized.' }
    Same-Phone
    $uid=Scalar 'ADB identity' 'id -u'
    if ($Root -and $uid -eq '2000') {
        $script:restore=$true
        [void](Adb -Arguments @('-s',$Serial,'root') -Seconds 20 -Required)
        [void](Adb -Arguments @('-s',$Serial,'wait-for-device') -Seconds 25 -Required)
        Same-Phone
        $uid=Scalar 'after temporary ADB root' 'id -u'
    }
    if ($uid -ne '0') { throw 'Root metadata permissions unavailable. Use -Root explicitly, no other privilege change.' }
    if ($PrepareReadonlyPersist) {
        Mark 'Explicit user-authorized ordinary strictly RO original mount only, if absent and all invariants proven.'
        $prefix='prepare=1'
    } else {
        Mark 'Passive metadata verification only; no mount.'
        $prefix='prepare=0'
    }
    $r=Phone 'verify original persist RO and same-device cal metadata' ($prefix+[Environment]::NewLine+$PersistProbe) 45
    Same-Phone
    if (!$r.Success -or $r.Out -notmatch '(?m)^PERSIST_READONLY_SOURCE_METADATA_OK=1\r?$') {
        throw 'Persist original source metadata/mount unavailable or failed. Exact STOP reason above. No fallback, do not retry a denied mount.'
    }
    Mark 'Original partition RO and 24-byte calibration metadata confirmed; the real provider still must validate/use its contents. Not an audio or feedback success.'
    $script:exitCode=0
} catch {
    Mark ('STOP '+$_.Exception.Message)
} finally {
    if ($script:restore) {
        try {
            if ((Scalar 'restore-device' 'getprop ro.product.device') -cne 'flame') { throw 'Device changed.' }
            [void](Adb -Arguments @('-s',$Serial,'unroot') -Seconds 20 -Required)
            [void](Adb -Arguments @('-s',$Serial,'wait-for-device') -Seconds 25 -Required)
            if ((Scalar 'restored UID' 'id -u') -ne '2000') { throw 'UID restore failed.' }
            Mark 'ADB restored uid=2000'
        } catch { $script:exitCode=1; Mark ('Root restore unconfirmed: use .\adb.exe -s '+$Serial+' unroot') }
    }
    Write-Host ('Private metadata report: '+$report)
}
exit $script:exitCode
