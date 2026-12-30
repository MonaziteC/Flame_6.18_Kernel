#!/bin/bash
# Actual split Android policy + exact reviewed source-only deltas. Strict checks
# are mandatory. All output is private host-only; never install compiler output.
# Usage: strict-final.sh SECILC35 COMPONENT_DIR EXACT_NARROW_VENDOR_CIL OUTPUT_FILE SEED_CIL SDSP_CIL SEED_ASSERT SDSP_ASSERT [GATE_CIL GATE_ASSERT]
set -euo pipefail
if [[ $# != 8 && $# != 10 ]]; then exit 2; fi
cc=$(realpath "$1"); p=$(realpath "$2"); vendor=$(realpath "$3"); out=$4; shift 4
s=$(cd "$(dirname "$0")" && pwd)
# The original source policy has already been hash-locked through v2 graphics,
# socket, and v3 property-audit.py transforms; regenerate them independently.
[[ $(sha256sum "$vendor" | cut -d' ' -f1) == 0b0a100bb9e2d0a68100342cb6ff9403f7bc824302ed82530e5f5a140d62a302 ]]
[[ $(sha256sum "$cc" | cut -d' ' -f1) == "$(cat "$s/secilc35.sha256")" ]]
(cd "$p" && sha256sum -c "$s/platform-components.sha256")
# Every assertion remains active. No compiler bypass flags are accepted.
"$cc" -m -M true -G -c 35 -o "$out" -f /dev/null \
 "$p/system__etc__selinux__plat_sepolicy.cil" \
 "$p/system__etc__selinux__mapping__202604.cil" \
 "$p/system__etc__selinux__plat_sepolicy_genfs_202604.cil" \
 "$p/system_ext__etc__selinux__mapping__202604.cil" \
 "$p/system_ext__etc__selinux__system_ext_sepolicy.cil" \
 "$p/product__etc__selinux__mapping__202604.cil" \
 "$p/product__etc__selinux__product_sepolicy.cil" \
 "$p/vendor__etc__selinux__plat_pub_versioned.cil" \
 "$vendor" "$p/odm__etc__selinux__odm_sepolicy.cil" \
 "$@" "$s/property-negative.cil"
echo STRICT_ALL_ASSERTIONS_ENABLED_PASS
