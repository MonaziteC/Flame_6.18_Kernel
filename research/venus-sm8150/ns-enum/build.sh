#!/usr/bin/env bash
set -euo pipefail
src=$(realpath "${1:?path to B ACK source}")
out=$(realpath "${2:?path to B kernel output}")
here=$(cd "$(dirname "$0")" && pwd)
bash -n "$here/build.sh"
bash -n "$here/enum.sh"
bash -n "$here/../late-enum/stage1.sh"
for cfg in CONFIG_OF_DYNAMIC=y CONFIG_MODULES=y CONFIG_VIDEO_QCOM_VENUS=m CONFIG_ARM_SMMU=y; do
  grep -Fxq "$cfg" "$out/.config"
done
test -s "$out/Module.symvers"
test -s "$out/include/config/kernel.release"
for sym in of_changeset_action of_get_property of_changeset_update_prop_string of_changeset_apply bus_register_notifier iommu_group_get iommu_group_id; do
  awk -v sym="$sym" '$2 == sym { ok=1 } END { exit !ok }' "$out/Module.symvers" || { echo "missing export: $sym"; exit 1; }
done
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$here"/{Kbuild,flame_venus_enum.c} "$tmp/"
make -C "$src" O="$out" M="$tmp" ARCH=arm64 LLVM=1 modules
mkdir -p "$here/kit"
cp "$here/../late-enum/stage1.sh" "$here/kit/"
cp "$tmp/flame_venus_enum.ko" "$here/enum.sh" "$out/include/config/kernel.release" "$here/kit/"
(cd "$here/kit" && sha256sum flame_venus_enum.ko kernel.release enum.sh stage1.sh > SHA256SUMS)
