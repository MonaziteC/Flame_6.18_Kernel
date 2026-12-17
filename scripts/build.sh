#!/usr/bin/env bash
set -euo pipefail
root=$PWD
out=$root/out
mkdir -p "$out" artifacts
ref=${ACK_REF:-refs/heads/android17-6.18}
[[ $ref == refs/heads/android17-6.18 || $ref =~ ^[0-9a-f]{40}$ ]] || exit 2
git init -q common
git -C common fetch --depth=1 --no-tags https://android.googlesource.com/kernel/common "$ref"
git -C common checkout --detach FETCH_HEAD
git -C common rev-parse HEAD | tee artifacts/ACK_SHA
shopt -s nullglob
for patch in patches/{android,sm8150,flame,drivers}/*.patch; do
  git -C common apply "$root/$patch"
done
build() { make -C common O="$out" ARCH=arm64 LLVM=1 -j"$(nproc)" "$@"; }
build gki_defconfig
version=$(build -s --no-print-directory kernelversion)
[[ $version == 6.18* ]]
cp out/.config artifacts/gki.config
grep 'sm8150-' common/arch/arm64/boot/dts/qcom/Makefile > artifacts/boards.txt || true
build Image modules
cp out/arch/arm64/boot/Image out/Module.symvers artifacts/
if grep -q 'sm8150-google-flame\.dtb' artifacts/boards.txt; then
  build qcom/sm8150-google-flame.dtb
  cp out/arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb artifacts/
fi
find out -name '*.ko' -print0 | tar -czf artifacts/modules.tar.gz --null -T -
(cd artifacts && sha256sum * > ../sums && mv ../sums SHA256SUMS)
