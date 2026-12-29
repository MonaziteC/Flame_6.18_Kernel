#!/system/bin/sh
set -eu
cd "$(dirname "$0")"
fail() { echo "$*" >&2; exit 1; }
mode=${1:-check}
case "$mode" in check|enumerate|verify) ;; *) fail 'use check, enumerate or verify' ;; esac
[ "$(getprop sys.boot_completed)" = 1 ] || fail 'Android not ready'
[ "$(getenforce)" = Enforcing ] || fail 'expected Enforcing'
[ "$(cat /proc/sys/kernel/modules_disabled)" = 0 ] || fail 'module loading disabled'
[ "$(uname -r)" = "$(cat kernel.release)" ] || fail 'kernel release mismatch'
sha256sum -c SHA256SUMS
node=/proc/device-tree/soc@0/video-codec@aa00000
dev=/sys/bus/platform/devices/aa00000.video-codec
check_idle() {
  for m in venus_core venus_dec venus_enc; do
    [ ! -d "/sys/module/$m" ] || fail "unexpected $m"
  done
  [ ! -L "$dev/driver" ] || fail 'unexpected driver binding'
  count=0
  for r in /sys/class/remoteproc/remoteproc*; do
    [ -r "$r/state" ] || continue
    [ "$(cat "$r/state")" = running ] || fail "remoteproc unhealthy: $r"
    count=$((count + 1))
  done
  [ "$count" -eq 4 ] || fail 'expected four remote processors'
}
verify_ns() {
  check_idle
  [ "$(cat /sys/module/flame_venus_enum/parameters/ns_ready)" = Y ] || fail 'unexpected IOMMU spec'
  [ "$(tr -d '\000' < "$node/status")" = okay ] || fail 'node disabled'
  smmu=/proc/device-tree/soc@0/iommu@15000000
  ph=$(od -An -tx1 "$smmu/phandle" | tr -d '[:space:]')
  [ "${#ph}" = 8 ] && [ "$ph" != 00000000 ] || fail 'bad SMMU phandle'
  cells=$(od -An -tx1 "$node/iommus" | tr -d '[:space:]')
  [ "$cells" = "${ph}0000230000000060" ] || fail 'wrong SMMU, stream ID, mask or tuple count'
  [ -L "$dev/iommu_group" ] || fail 'missing group'
  group=$(readlink -f "$dev/iommu_group") || fail 'unresolved group'
  set -- "$group"/devices/*
  [ "$#" = 1 ] && [ -L "$1" ] && [ -d "$1" ] &&
    [ "$(readlink -f "$1")" = "$(readlink -f "$dev")" ] || fail 'unexpected group membership'
  echo "NS verified: $group, stream 0x2300 mask 0x60"
}
if [ "$mode" = verify ]; then
  verify_ns
  exit 0
fi
check_idle
[ ! -d /sys/module/flame_venus_enum ] || fail 'already attempted'
[ ! -d "$dev" ] || fail 'device already exists'
[ "$(tr -d '\000' < "$node/status")" = disabled ] || fail 'expected B DTB'
echo "B preflight OK, uptime $(cat /proc/uptime)"
[ "$mode" = enumerate ] || exit 0
echo 'D0 requesting enumeration, no firmware'
insmod ./flame_venus_enum.ko ns_only=1
verify_ns
dmesg | grep 'flame-venus-enum:' || fail 'no trace'
dmesg | grep -q 'flame-venus-enum: D3 apply=0 available=1' || fail 'no successful OF update'
[ -d "$dev" ] && [ -L "$dev/iommu_group" ] || fail 'device or group missing'
check_idle
echo "unbound device, group $(readlink "$dev/iommu_group")"
