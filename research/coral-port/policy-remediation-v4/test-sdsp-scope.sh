#!/bin/bash
# Synthetic neverallow stress, no actual user/vendor data or device access.
set -euo pipefail
[[ $# == 1 ]] || exit 2
sc=$(realpath "$1"); src=$(cd "$(dirname "$0")" && pwd)
d=$(mktemp -d);trap 'rm -rf "$d"' EXIT;cd "$d"
run() { "$sc" -m -M true -G -c 35 -o /dev/null -f /dev/null "$src/sdsp-fixture.cil" "$src/sdsp_device-sensors-only.cil" "$src/sdsp-sensors-only-negative.cil" "$@"; }
run > good.log 2>&1
printf 'Synthetic sensors-only policy strict compile PASS\n'
reject() {
  printf '%s\n' "$2" > deliberate-violation.cil
  if run deliberate-violation.cil > bad.log 2>&1; then
    echo "FAIL: $1 unexpectedly accepted"; exit 1
  fi
  grep -Eq 'neverallow(x)? check failed' bad.log
  printf 'Rejected prohibited %s PASS\n' "$1"
}
reject 'CHRE native SDSP open' '(allow chre vendor_flame_sdsp_rpc_device (chr_file (open read ioctl)))'
reject 'unrelated domain native SDSP' '(allow outside_client vendor_flame_sdsp_rpc_device (chr_file (open read ioctl)))'
reject 'sensors write' '(allow sensors vendor_flame_sdsp_rpc_device (chr_file (write)))'
reject 'sensors unreviewed ioctl' '(allowx sensors vendor_flame_sdsp_rpc_device (ioctl chr_file (0x5204)))'
reject 'sensors root-PD/create/legacy ioctl' '(allowx sensors vendor_flame_sdsp_rpc_device (ioctl chr_file (0x5201 0x5205 0x5206 0x5209)))'
