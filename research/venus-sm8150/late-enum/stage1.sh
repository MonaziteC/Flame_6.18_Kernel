#!/system/bin/sh
# Run next to the unmodified B kit. Never load the decoder or encoder.
set -eu
cd "$(dirname "$0")"
fail() { echo "STOP: $*" >&2; exit 1; }
mode=${1:-check}
case "$mode" in check|start|status) ;; *) fail "use check, start or status" ;; esac
dev=/sys/bus/platform/devices/aa00000.video-codec
dt=/proc/device-tree/soc@0/video-codec@aa00000
[ "$(getprop sys.boot_completed)" = 1 ] || fail 'wait for Android'
[ "$(getenforce)" = Enforcing ] || fail 'expected Enforcing'
[ -d /sys/module/flame_venus_enum ] || fail 'no D module on this boot'
[ "$(tr -d '\000' < "$dt/status")" = okay ] || fail 'DT not enabled by D'
[ -d "$dev" ] && [ -L "$dev/iommu_group" ] || fail 'device or IOMMU group missing'
group=$(readlink -f "$dev/iommu_group")
[ -d "$group/devices" ] || fail 'group not available'
echo "E group=$group uptime=$(cat /proc/uptime)"
for member in "$group"/devices/*; do
  echo "$member"
  [ "$member" = "$group/devices/aa00000.video-codec" ] || fail 'unexpected group topology; review before testing'
done
health() {
  [ ! -d /sys/module/venus_dec ] && [ ! -d /sys/module/venus_enc ] || fail 'codec module present'
  count=0
  for f in /sys/class/remoteproc/remoteproc*/state; do
    [ -r "$f" ] || continue
    state=$(cat "$f")
    echo "$f $state"
    [ "$state" = running ] || fail 'remoteproc unhealthy'
    count=$((count + 1))
  done
  [ "$count" -eq 4 ] || fail 'expected four remote processors'
}
health
boot=$(cat /proc/sys/kernel/random/boot_id)
if [ "$mode" != status ]; then
  [ ! -L "$dev/driver" ] && [ ! -d /sys/module/venus_core ] || fail 'core already present'
  [ ! -e ".attempt-$boot" ] || fail 'attempt already made on this boot'
  [ -f core.list ] && [ -s venus-core.ko ] || fail 'missing B core kit'
  [ "$(tail -n 1 core.list)" = venus-core.ko ] || fail 'unexpected core.list'
  if grep -Eq 'venus[-_](dec|enc)' core.list; then fail 'unexpected decoder or encoder'; fi
  sh ./venus-manual.sh check
  if [ "$mode" = check ]; then
    echo 'E preflight only; no module loaded'
    exit 0
  fi
  mkdir ".attempt-$boot" || fail 'unable to record attempt'
  echo 'E starting sm8150_stage=1'
  sh ./venus-manual.sh 1
  health
fi
[ -L "$dev/driver" ] || fail 'core unbound'
[ "$(basename "$(readlink "$dev/driver")")" = qcom-venus ] || fail 'unexpected driver'
[ "$(cat /sys/module/venus_core/parameters/sm8150_stage)" = 1 ] || fail 'wrong stage'
echo 'E stage 1 bound; verify all four milestones in the host log'
dmesg | grep -Ei 'venus|aa00000|arm-smmu|iommu.*fault|remoteproc.*crash' || true
