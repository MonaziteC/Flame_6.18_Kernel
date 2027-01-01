#!/usr/bin/env bash
# Rebuild without reflashing, retagging a .ko or touching a connected phone.
set -euo pipefail
src=$(realpath "${1:?prepared R13 source}")
config=$(realpath "${2:?R11/R12 release .config}")
out=$(realpath -m "${3:?new build output}")
[[ ! -e $out ]] || { echo 'choose a fresh output' >&2; exit 2; }
[[ $(sha256sum "$config"|cut -d' ' -f1) == ea81082b5f68415789db98a5077fbefeb8b4f2f89310d09a2f9e8b921c02b1a4 ]]
[[ $(clang --version|head -n1) == 'Debian clang version 19.1.7 (3+b1)' ]]
export ARCH=arm64 LLVM=1 LOCALVERSION=-g3dd93d5f1d92-dirty-f25-r13-joint
export KBUILD_BUILD_USER=flame KBUILD_BUILD_HOST=builder KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Fri, 01 Jan 2027 00:00:00 +0000'
export KCFLAGS="-ffile-prefix-map=$src=. -ffile-prefix-map=$out=./out"
mkdir -p "$out"; cp "$config" "$out/.config"
m=(make -C "$src" O="$out")
"${m[@]}" olddefconfig
cmp "$config" "$out/.config"
[[ $("${m[@]}" --no-print-directory -s kernelrelease) == 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint ]]
"${m[@]}" -j"${JOBS:-4}" Image.gz modules qcom/sm8150-google-flame.dtb
[[ $(sha256sum "$out/arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb"|cut -d' ' -f1) == 41413a1eb22224f9d8fae44a842f87d1c17310d863616ba19c68f862b277c15b ]]
printf 'Kernel, raw board, in-tree modules only; do not package until direct DT, 9 external modules, BTF and API CRCs are independently checked.\n'
