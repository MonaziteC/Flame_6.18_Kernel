#!/bin/bash
# Rebuild the final exact merged vendor **source policy** privately and then
# compile it against the actual nine other split CILs + independent assertions.
# No policy loading or vendor image editing. No assertion bypass allowed.
# Usage: strict-early-final.sh SECILC35 EXACT_COMPONENT_DIR MERGED_VENDOR_CIL NEGATIVE_DIR HOST_AUDIT_BIN
set -euo pipefail
[[ $# == 5 ]] || exit 2
sc=$(realpath "$1"); p=$(realpath "$2"); v=$(realpath "$3"); a=$(realpath "$4"); out=$5
s=$(cd "$(dirname "$0")" && pwd)
(cd "$p" && sha256sum -c "$s/platform-components.sha256")
[[ $(sha256sum "$sc" | cut -d' ' -f1) == "$(cat "$s/secilc35.sha256")" ]]
[[ $(sha256sum "$v" | cut -d' ' -f1) == "$(cat "$s/final-merged-vendor.sha256")" ]]
(cd "$a" && sha256sum -c "$s/final-negatives.sha256")
"$sc" -m -M true -G -c 35 -o "$out" -f /dev/null \
 "$p/system__etc__selinux__plat_sepolicy.cil" \
 "$p/system__etc__selinux__mapping__202604.cil" \
 "$p/system__etc__selinux__plat_sepolicy_genfs_202604.cil" \
 "$p/system_ext__etc__selinux__mapping__202604.cil" \
 "$p/system_ext__etc__selinux__system_ext_sepolicy.cil" \
 "$p/product__etc__selinux__mapping__202604.cil" \
 "$p/product__etc__selinux__product_sepolicy.cil" \
 "$p/vendor__etc__selinux__plat_pub_versioned.cil" \
 "$v" "$p/odm__etc__selinux__odm_sepolicy.cil" \
 "$a/property-negative.cil" "$a/seed-negative.cil" \
 "$a/sdsp-sensors-only-negative.cil" "$a/gate-negative.cil" "$a/early-negative.cil" "$a/sole-writer-negative.cil"
echo STRICT_EARLY_ALL_ASSERTIONS_ENABLED_PASS
