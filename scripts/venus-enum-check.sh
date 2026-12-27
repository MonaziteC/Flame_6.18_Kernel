#!/system/bin/sh
# Read-only check. Does not insert, bind or open the codec.
set -eu
fail() { echo "$*" >&2; exit 1; }
[ "$(getprop sys.boot_completed)" = 1 ] || fail "boot incomplete"
[ "$(getenforce)" = Enforcing ] || fail "expected Enforcing"
node=/proc/device-tree/soc@0/video-codec@aa00000
dev=/sys/bus/platform/devices/aa00000.video-codec
[ "$(tr -d '\000' < "$node/status")" = okay ] || fail "unexpected DT status"
[ -d "$dev" ] || fail "no Venus platform device"
[ ! -L "$dev/driver" ] || fail "driver bound, stop"
for m in venus_core venus_dec venus_enc; do
  [ ! -d "/sys/module/$m" ] || fail "$m loaded, stop"
done
count=0
for r in /sys/class/remoteproc/remoteproc*; do
  [ -r "$r/state" ] || continue
  name=$(cat "$r/name")
  state=$(cat "$r/state")
  echo "$name $state"
  [ "$state" = running ] || fail "remoteproc unhealthy"
  count=$((count + 1))
done
[ "$count" -eq 4 ] || fail "expected four remote processors"
echo "uptime $(cat /proc/uptime)"
if [ -L "$dev/iommu_group" ]; then readlink "$dev/iommu_group"; fi
echo "Venus enumerated, unbound, no Venus modules"
