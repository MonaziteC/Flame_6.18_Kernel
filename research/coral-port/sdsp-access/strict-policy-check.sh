#!/bin/bash
# Read-only audit of an exact Android policy; strict assertions remain enabled.
# Usage: strict-policy-check.sh SECILC35 ORIGINAL_VENDOR_CIL COMPONENT_DIR OUT_NEW
set -euo pipefail
if [[ $# != 4 ]]; then exit 2; fi
sc=$(realpath "$1"); vendor=$(realpath "$2"); p=$(realpath "$3"); out=$4
src=$(cd "$(dirname "$0")" && pwd)
[[ ! -e "$out" ]] || exit 2
mkdir -p "$out"; cd "$out"
args=(-m -M true -G -c 35
 "$p/system__etc__selinux__plat_sepolicy.cil"
 "$p/system__etc__selinux__mapping__202604.cil"
 "$p/system__etc__selinux__plat_sepolicy_genfs_202604.cil"
 "$p/system_ext__etc__selinux__mapping__202604.cil"
 "$p/system_ext__etc__selinux__system_ext_sepolicy.cil"
 "$p/product__etc__selinux__mapping__202604.cil"
 "$p/product__etc__selinux__product_sepolicy.cil"
 "$p/vendor__etc__selinux__plat_pub_versioned.cil"
 "$vendor"
 "$p/odm__etc__selinux__odm_sepolicy.cil")
set +e
"$sc" -o baseline.bin -f baseline.fc "${args[@]}" > baseline.log 2>&1
rc1=$?
"$sc" -o candidate.bin -f candidate.fc "${args[@]}" "$src/sdsp_device.cil" "$src/audit.cil" > candidate.log 2>&1
rc2=$?
set -e
# Do not conceal existing neverallow violations. The real go/no-go requires 0.
printf 'baseline_rc=%d candidate_rc=%d\n' "$rc1" "$rc2"
if (( rc1 || rc2 )); then
  grep -E '^neverallow.*failed' baseline.log | sort > baseline.assertions || :
  grep -E '^neverallow.*failed' candidate.log | sort > candidate.assertions || :
  if [[ -s baseline.assertions && -s candidate.assertions ]]; then
    diff -u baseline.assertions candidate.assertions || :
  fi
  echo 'BLOCKED: strict policy build is not clean. No vendor integration.'
  exit 1
fi
echo 'Strict policy and private SDSP negative assertions passed; offline only.'
