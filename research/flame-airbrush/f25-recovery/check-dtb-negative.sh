#!/bin/bash
# Negative gates on disposable copies of an already-reviewed compiled DTB.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dtb=${1:?compiled F25 Flame DTB}
bash "$here/check-dtb.sh" "$dtb"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
pcie=/soc@0/pcie@1c08000
smmu=$(fdtget -t x "$dtb" /soc@0/iommu@15000000 phandle)
tlmm=$(fdtget -t x "$dtb" /soc@0/pinctrl@3100000 phandle)
bad() {
  cp "$dtb" "$tmp/bad.dtb"
  fdtput -t x "$tmp/bad.dtb" "$pcie" "$@"
  if bash "$here/check-dtb.sh" "$tmp/bad.dtb" >/dev/null 2>&1; then
    echo "FAIL: accepted invalid $*" >&2
    exit 1
  fi
}
bad iommu-map 0 "$smmu" 1e00 1 100 "$smmu" 1e01 1
bad iommu-map 0 "$smmu" 1e7e 1 100 "$smmu" 1e00 1
bad iommu-map-mask ff
bad perst-gpios "$tlmm" 66 0
echo 'PASS 4 rejected DTB variants (generic SID, swapped SID, masked BDF, camera PERST)'
