#!/usr/bin/env bash
# Source-only reproducible module candidate; never accesses a phone.
set -euo pipefail
if [ "$#" != 3 ]; then
 echo "Usage: $0 R15_KERNEL_SOURCE R15_KERNEL_OUT NEW_STAGE" >&2; exit 2
fi
here="$(cd "$(dirname "$0")" && pwd)"
src="$(realpath "$1")"; out="$(realpath "$2")"; stage="$(realpath -m "$3")"
test ! -e "$stage"
test "$(cat "$out/include/config/kernel.release")" = '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r15-joint'
test "$(sha256sum "$out/vmlinux.symvers" | awk '{print $1}')" = '59e936e1abd0821f9c4a052fabf909ecbbae5e1d804a03658c586446f376aa5b'
# Exact R15 prepared source/header ABI and actual compiler/toolchain must be
# supplied by the independently reviewed R15 baseline and its build receipt.
grep -q 'CONFIG_VIDEO_QCOM_VENUS=m' "$out/.config"
mkdir -p "$stage/drivers/media/platform/qcom/venus"
cp -aL "$src/drivers/media/platform/qcom/venus/." "$stage/drivers/media/platform/qcom/venus/"
patch -p1 -d "$stage" < "$here/0001-r16-guarded-native-avc-hevc-encoder.patch"
make -C "$src" O="$out" M="$stage/drivers/media/platform/qcom/venus" ARCH=arm64 LLVM=1 -j "${JOBS:-8}" modules
python3 "$here/audit_abi.py" --kernel-out "$out" --module-dir "$stage/drivers/media/platform/qcom/venus"
