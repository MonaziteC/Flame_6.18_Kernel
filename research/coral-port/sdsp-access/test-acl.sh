#!/bin/bash
# Synthetic compiler tests: independent of Android policy and all device I/O.
# Usage: test-acl.sh SECILC35 OUT_NEW
set -euo pipefail
if [[ $# != 2 || -e "$2" ]]; then exit 2; fi
sc=$(realpath "$1"); src=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$2"; cd "$2"
run() { "$sc" -m -M true -G -c 35 -o fixture.bin -f fixture.fc "$src/policy-fixture.cil" "$src/sdsp_device.cil" "$src/audit.cil" "$@"; }
run > good.log 2>&1
n=0
reject() {
  n=$((n+1))
  printf '%s\n' "$1" > deliberate-violation.cil
  if run deliberate-violation.cil > "bad-$n.log" 2>&1; then
    echo "FAIL: violation unexpectedly accepted ($n)"; exit 1
  fi
  grep -Eq 'neverallow(x)? check failed' "bad-$n.log"
}
reject '(allow outside_client vendor_flame_sdsp_rpc_device (chr_file (open read ioctl)))'
reject '(allow sensors vendor_flame_sdsp_rpc_device (chr_file (write)))'
reject '(allowx chre vendor_flame_sdsp_rpc_device (ioctl chr_file (0x5204)))'
reject '(allowx sensors vendor_flame_sdsp_rpc_device (ioctl chr_file (0x5201 0x5205 0x5206 0x5209)))'
echo 'Synthetic policy good and four deliberate over-permission cases rejected.'
