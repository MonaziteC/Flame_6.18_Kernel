#!/system/bin/sh
# Read-only. No insmod, no automatic enumeration. Package with EXPLICIT new
# experimental kernel release and manifest, not the R7 ABI-check-only KO.
set -eu
cd "$(dirname "$0")"
kit=$(pwd -P)
fail() { echo "FAIL: $*" >&2; exit 1; }
mode=${1:-before}
[ "$mode" = before ] || [ "$mode" = after ] || fail "before / after only"
[ -r experimental-kernel.release ] || fail 'candidate release manifest missing'
release=$(cat experimental-kernel.release)
[ "$(uname -r)" = "$release" ] || fail 'wrong kernel'
case "$release" in *-f25-r7|*-f25-r8) fail 'stable R7/R8 is not the experimental kernel';; esac
[ "$(getprop sys.boot_completed)" = 1 ] || fail 'boot incomplete'
[ "$(getenforce)" = Enforcing ] || fail 'SELinux must remain Enforcing'
[ "$(cat /proc/sys/kernel/modules_disabled)" = 0 ] || fail 'module loading disabled'
uptime=$(cut -d. -f1 /proc/uptime)
[ "$uptime" -ge 300 ] || fail 'wait five minutes of successful boot'
sha256sum -c SHA256SUMS || fail 'candidate payload mismatch'
fwroot=/vendor/firmware
(cd "$fwroot" && sha256sum -c "$kit/venus-firmware.sha256") || fail 'vendor Venus firmware differs'
for n in venus_core venus_dec venus_enc; do
	[ ! -d "/sys/module/$n" ] || fail "unexpected loaded module: $n"
done
[ ! -d /sys/bus/platform/drivers/qcom-venus ] || fail 'Venus core driver already registered'
count=0
for r in /sys/class/remoteproc/remoteproc*; do
	[ -r "$r/state" ] || continue
	[ "$(cat "$r/state")" = running ] || fail "remoteproc not running: $r"
	count=$((count+1))
done
[ "$count" -eq 4 ] || fail 'expected four running remote processors'
node=/proc/device-tree/soc@0/video-codec@aa00000
dev=/sys/bus/platform/devices/aa00000.video-codec
[ -d "$node" ] || fail 'direct candidate DT absent'
if [ "$mode" = before ]; then
	[ "$(tr -d '\000' < "$node/status")" = disabled ] || fail 'Venus not initially disabled'
	[ ! -e "$dev" ] || fail 'Venus already enumerated'
	[ ! -d /sys/module/flame_venus_gate ] || fail 'gate already attempted'
	echo PRECHECK_OK
else
	[ "$(tr -d '\000' < "$node/status")" = okay ] || fail 'status change incomplete'
	[ -d "$dev" ] && [ -L "$dev/iommu_group" ] || fail 'device/group absent'
	[ ! -L "$dev/driver" ] || fail 'unexpected driver binding'
	[ -d /sys/module/flame_venus_gate ] || fail 'gate module absent'
	log=$(dmesg | grep 'flame-venus-gate:')
	echo "$log"
	! printf '%s\n' "$log" | grep -q GFAIL_STOP || fail 'gate failed; RAM reboot required'
	[ "$(printf '%s\n' "$log" | grep -c GREADY)" = 1 ] || fail 'expected exactly one GREADY'
	group=$(readlink -f "$dev/iommu_group")
	[ "$(ls -1 "$group/devices" | wc -l)" = 1 ] || fail 'IOMMU group not exclusive'
	[ "$(cat "$group/type")" = DMA ] || fail 'not strict DMA domain'
	cat "$group/reserved_regions"
	echo ENUM_ONLY_OK
fi
