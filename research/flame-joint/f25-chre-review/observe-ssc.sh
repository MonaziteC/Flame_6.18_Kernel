#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Read-only R11/R12 SSC precondition observer. Never starts CHRE or certifies a hub.
# Stream into the already running Android shell; no remote file installation.
# Output intentionally omits PID, raw boot ID, sensor IDs and raw device logs.
export LC_ALL=C
V=/vendor
D=/dev
P=/proc
S=/sys/devices/platform/soc/5c00000.remoteproc
GATE=afcf34fce1c8fc354229a79f0f65448ca4d791fd8f5f151bace47b4f340b40f4
LISTENER=417904a83448bf7a8750a93d37155a4635299bdf61967d617387c0dfa645801b
die() { printf '%s\n' "HOLD: $1; CHRE and gestures untested" >&2; exit 2; }
prop() { actual=$(getprop "$1") || return 1; [ "$actual" = "$2" ]; }
digest() {
    line=$(sha256sum "$1" 2>/dev/null) || return 1
    [ "${line%% *}" = "$2" ]
}
uint32() {
    case "$1" in 0) return 0;; ''|0*|*[!0-9]*) return 1;; esac
    [ "${#1}" -lt 10 ] || { [ "${#1}" -eq 10 ] && [ "$1" -le 4294967295 ]; }
}
observe() {
    [ "$(getenforce)" = Enforcing ] || die "SELinux not verified"
    prop ro.product.vendor.device flame && prop ro.boot.flame_sensor_registry 1 &&
        prop sys.boot_completed 1 || die "Flame or completed boot not verified"
    prop init.svc.vendor.sensors running && prop init.svc.vendor.sensors-hal-2-0-multihal running &&
        prop vendor.flame.sensor.listener_registered 1 &&
        prop vendor.flame.sensor.registry_ready 1 && prop vendor.flame.sensor.ssc_ready 1 &&
        prop vendor.flame.sensor.first_hal_started 1 && prop vendor.flame.sensor.first_hal_released 1 &&
        prop vendor.flame.sensor.recovery_phase idle &&
        prop vendor.flame.sensor.suid_observed 'ready:r=ok,a=ok,g=ok' || die "cold listener, HAL or SUID proof missing"
    rp_match=
    # Anchor to the actual SDSP platform device, not a global remoteproc index.
    for r in "$S"/remoteproc/remoteproc[0-9]*; do
        [ -d "$r" ] && [ ! -L "$r" ] || die "physical SLPI topology unavailable"
        ix=${r##*/remoteproc}
        case "$ix" in ''|*[!0-9]*) die "invalid physical SLPI index";; esac
        rn=$(cat "$r/name") || die "physical SLPI name inaccessible"
        [ "$rn" = slpi ] || continue
        [ -z "$rp_match" ] || die "ambiguous physical SLPI"
        rp_match=$r
    done
    [ -n "$rp_match" ] && [ "$(cat "$rp_match/state")" = running ] || die "physical SLPI not verified"
    epoch=$(cat "$S/flame_slpi_crash_count") && uint32 "$epoch" &&
        prop vendor.flame.sensor.boot_epoch "$epoch" && prop vendor.flame.sensor.listener_epoch "$epoch" ||
        die "physical cold epoch mismatch"
    pid=$(pidof flame_sscrpcd) || die "listener missing or inaccessible"
    case "$pid" in ''|0|0*|*[!0-9]*) die "no single listener";; esac
    base=$P/$pid
    [ "$(readlink "$base/exe")" = "$V/bin/flame_sscrpcd" ] &&
        digest "$base/exe" "$LISTENER" && digest "$V/bin/flame_ssc_gate" "$GATE" ||
        die "R11/R12 live listener or gate identity not verified"
    [ "$(awk '/^Uid:/{ print $2, $3, $4, $5 }' "$base/status")" = '1000 1000 1000 1000' ] ||
        die "listener UID not verified"
    [ -c "$D/fastrpc-sdsp" ] || die "SDSP node not verified"
    dev=$(stat -Lc '%d:%i:%t:%T' "$D/fastrpc-sdsp") && [ -n "$dev" ] || die "SDSP metadata inaccessible"
    opened=0; eventfd=0
    for f in "$base"/fd/*; do
        target=$(readlink "$f" 2>/dev/null) || continue
        case "$target" in
            "$D/fastrpc-sdsp") fddev=$(stat -Lc '%d:%i:%t:%T' "$f" 2>/dev/null) && [ "$fddev" = "$dev" ] && opened=1;;
            'anon_inode:[eventfd]') eventfd=1;;
        esac
    done
    [ "$opened:$eventfd" = 1:1 ] || die "live SDSP and eventfd pair not observed"
    # Stat field 22 is process starttime; constrain the comm to remove parsing ambiguity.
    ticks=$(awk '$2=="(flame_sscrpcd)"{print $22}' "$base/stat") || die "listener lifetime unavailable"
    case "$ticks" in ''|*[!0-9]*) die "listener start time unavailable";; esac
    boot=$(cat "$P/sys/kernel/random/boot_id") || die "boot identity unavailable"
    printf '%s\n' "$boot" | grep -Eq '^[[:xdigit:]]{8}(-[[:xdigit:]]{4}){3}-[[:xdigit:]]{12}$' ||
        die "invalid boot identity"
    printf '%s:%s:%s:%s:%s\n' "$boot" "$pid" "$ticks" "$epoch" "${rp_match##*/}"
}
[ "$#" -eq 0 ] || die "no actions or arguments supported"
one=$(observe) || exit 2
two=$(observe) || exit 2
[ "$one" = "$two" ] || die "listener or boot changed during observations"
printf '%s\n' 'SSC_COLD_LISTENER_OBSERVED; CHRE=UNTESTED; ELMYRA=UNTESTED; SOLI=UNTESTED; NO_ACTION'
