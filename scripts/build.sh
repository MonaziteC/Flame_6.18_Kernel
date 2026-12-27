#!/usr/bin/env bash
set -euo pipefail
root=$PWD
out=$root/out
mkdir -p "$out" artifacts
ref=${ACK_REF:-3dd93d5f1d922d5aa97103f2322c46b724c62e17}
[[ $ref == refs/heads/android17-6.18 || $ref =~ ^[0-9a-f]{40}$ ]] || exit 2
git init -q common
git -C common fetch --depth=1 --no-tags https://android.googlesource.com/kernel/common "$ref"
git -C common checkout --detach FETCH_HEAD
git -C common rev-parse HEAD | tee artifacts/ACK_SHA
shopt -s nullglob
for patch in patches/{android,sm8150,flame,drivers}/*.patch; do
  git -C common apply "$root/$patch"
done
gfx_patches=(
  research/graphics/0001-simpledrm-accept-android-linear-abgr8888.patch
  research/graphics/0002-simpledrm-accept-android-linear-bgra8888.patch
)
for gfx in "${gfx_patches[@]}"; do
  git -C common apply --check "$root/$gfx"
  git -C common apply "$root/$gfx"
done
git -C common apply --reverse --check "$root/${gfx_patches[1]}"
sha256sum "${gfx_patches[@]}" > artifacts/graphics-source.sha256
compiler=()
if [[ ${USE_CCACHE:-0} == 1 ]]; then
  command -v ccache >/dev/null
  compiler=('CC=ccache clang')
fi
build() { make -C common O="$out" ARCH=arm64 LLVM=1 "${compiler[@]}" -j"$(nproc)" "$@"; }
bash scripts/board.sh
build gki_defconfig
cp out/.config artifacts/gki.config
bash common/scripts/kconfig/merge_config.sh -m -O out out/.config configs/flame.config
build olddefconfig
cp out/.config artifacts/flame.config
while read -r setting; do
  grep -Fxq "$setting" out/.config || echo "$setting"
done < configs/flame.config | tee artifacts/missing-builtins.txt
if ! grep -Fxq CONFIG_VIDEO_QCOM_VENUS=m out/.config; then
  echo "::error::Manual Venus validation requires modules"
  exit 1
fi
version=$(build -s --no-print-directory kernelversion)
[[ $version == 6.18* ]]
grep 'sm8150-' common/arch/arm64/boot/dts/qcom/Makefile > artifacts/boards.txt || true
if grep -q 'sm8150-google-flame\.dtb' artifacts/boards.txt; then
  build qcom/sm8150-google-flame.dtb
  cp out/arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb artifacts/
fi
bash scripts/check-dtb.sh artifacts/sm8150-google-flame.dtb
build Image Image.lz4 modules
bash scripts/pack-venus.sh
test -s out/drivers/gpu/drm/sysfb/simpledrm.o
test -s out/drivers/gpu/drm/drm_format_helper.o
grep -Fx CONFIG_DRM_SIMPLEDRM=y out/.config
grep -Fx CONFIG_DRM_MSM=y out/.config
sha256sum out/drivers/gpu/drm/{sysfb/simpledrm,drm_format_helper}.o > artifacts/graphics-objects.sha256
cp out/arch/arm64/boot/{Image,Image.lz4} out/Module.symvers artifacts/
find out -name '*.ko' -print0 | tar -czf artifacts/modules.tar.gz --null -T -
(cd artifacts && sha256sum * > ../sums && mv ../sums SHA256SUMS)
if [[ -s artifacts/missing-builtins.txt ]]; then
  echo "::error::Required built-ins missing, see missing-builtins.txt"
  exit 1
fi
