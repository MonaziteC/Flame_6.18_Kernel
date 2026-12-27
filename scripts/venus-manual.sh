#!/system/bin/sh
# Run from the unpacked kit in a privileged diagnostic shell.
set -eu
cd "$(dirname "$0")"
fail() { echo "$*" >&2; exit 1; }
stage=${1:-check}
case "$stage" in check|1|2) ;; *) fail 'usage: sh venus-manual.sh check|1|2' ;; esac
[ "$(getprop sys.boot_completed)" = 1 ] || fail 'wait for Android boot'
[ "$(getenforce)" = Enforcing ] || fail 'expected Enforcing'
[ "$(cat /proc/sys/kernel/modules_disabled)" = 0 ] || fail 'kernel module loading disabled'
[ "$(uname -r)" = "$(cat kernel.release)" ] || fail 'kernel release mismatch'
[ ! -d /sys/module/venus_core ] || fail 'venus_core already loaded; use a fresh RAM boot'
sha256sum -c SHA256SUMS
for ext in mdt b00 b01 b02 b03 b04; do
  fw=/vendor/firmware/venus.$ext
  [ -s "$fw" ] && [ -r "$fw" ] || fail "missing or unreadable $fw"
done
sha256sum -c - <<'FIRMWARE'
0b99a93a958a403e5512a659063d27d9846eb1bfe3c681f2dd311c57a2f728de  /vendor/firmware/venus.b00
c897a78b6d5f36dee1b136c2964527352abca542684aeae7ec95b6271f5e7c92  /vendor/firmware/venus.b01
dce9316dc78752e190e19bddf5f8519dfb9237162c8ced1d963a6cb97fa425bc  /vendor/firmware/venus.b02
5f23fb18221eafa3bf9bb183cbb884a9d71e1823d9905a202a64757148db953e  /vendor/firmware/venus.b03
43b09596e1496809aaa964b34c146580f0566c86bc9d7218a1288fd15fb93424  /vendor/firmware/venus.b04
32f9f0f9e208b313549be5ae2040584d6e84b5e531764131f083a9675f51046d  /vendor/firmware/venus.mdt
FIRMWARE
count=0
for path in /sys/class/remoteproc/remoteproc*; do
  [ -f "$path/state" ] || continue
  echo "$(cat "$path/name"): $(cat "$path/state")"
  [ "$(cat "$path/state")" = running ] || fail 'remoteproc unhealthy'
  count=$((count + 1))
done
[ "$count" -eq 4 ] || fail 'expected four remote processors'
echo 'preflight complete'
[ "$stage" != check ] || exit 0
load_list() {
  while read -r file; do
    name=$(echo "${file%.ko}" | tr - _)
    if [ "$name" = venus_core ]; then
      insmod "./$file" sm8150_stage="$stage"
    elif [ ! -d "/sys/module/$name" ]; then
      insmod "./$file"
    fi
  done < "$1"
}
load_list core.list
[ -L /sys/bus/platform/devices/aa00000.video-codec/driver ] || fail 'core unbound; inspect dmesg, do not retry'
echo 'core bound'
[ "$stage" = 2 ] || exit 0
load_list decoder.list
for node in /sys/class/video4linux/video*; do
  [ -r "$node/name" ] || continue
  if [ "$(cat "$node/name")" = qcom-venus-decoder ]; then
    echo "decoder: /dev/${node##*/}"
    exit 0
  fi
done
fail 'decoder registration failed'
