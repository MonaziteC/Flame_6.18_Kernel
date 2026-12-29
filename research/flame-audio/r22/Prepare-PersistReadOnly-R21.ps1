# Windows PowerShell 5.1+. Metadata-only original persist preparation preserving security directories (R21).
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial='FLAME618',
    [switch]$Root,
    [switch]$PrepareReadonlyPersist
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$stamp=(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+$PID
$report=Join-Path $PSScriptRoot "Flame-R21-Persist-$stamp.txt"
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
try {
    Mark "R21 Pixel 4 original persist/audio metadata verification; target=$Serial"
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
    R21-MatchingProof
    if ($PrepareReadonlyPersist) {
        R21-AssertStorageABI
        Mark 'Explicitly authorize only an independent original RO+noload mount and genuine audio-only readonly subtree. Existing security/neighbor data stay visible.'
        $prefix='prepare=1'
    } else {
        Mark 'Passive metadata verification only; no mount.'
        $prefix='prepare=0'
    }
    $r=Phone 'verify original persist RO and same-device cal metadata' ($prefix+[Environment]::NewLine+$PersistProbe) 45
    Same-Phone
    if (!$r.Success -or $r.Out -notmatch '(?m)^PERSIST_READONLY_SOURCE_METADATA_OK=1\r?$') {
        throw 'Persist original source metadata/mount unavailable or failed. Exact STOP reason above. No fallback or retry of a denied mount; preserve any partial read-only state.'
    }
    Mark 'Original partition RO and exact 24/32-byte original storage metadata confirmed (stock reads 24); the real provider still must validate/use its contents. Not an audio or feedback success.'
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
