#!/usr/bin/env bash
# Run from an offline cloud build, against an explicitly prepared R12 kernel.
# This does not modify any phone, vendor image or real device.
set -euo pipefail
if (($# != 8)); then
    echo "usage: $0 ACK_SRC OUT R11_ZIP REPO R12_MANIFEST WORK KIT FLAME_ENV" >&2
    exit 2
fi
src=$(realpath "$1"); out=$(realpath "$2"); zip=$(realpath "$3")
repo=$(realpath "$4"); manifest=$(realpath "$5"); work=$(realpath -m "$6")
kit=$(realpath -m "$7"); env=$(realpath "$8")
here=$(cd "$(dirname "$0")" && pwd)
test ! -e "$work" && test ! -e "$kit"
mkdir -p "$work"
source "$env"
for tool in fdtget dtc qemu-system-aarch64 aarch64-linux-gnu-gcc python3 sha256sum; do
    command -v "$tool" || exit 2
done
(cd "$src" && sha256sum -c "$manifest") | tee "$work/source.log"
# Re-link complete Image and compile DTB. Runtime ramdisk modules stay exact R11 bytes.
# The subsequent ABI gate verifies all of their versioned imports, not just a target object.
make -C "$src" O="$out" ARCH=arm64 LLVM=1 HOSTCC="$FLAME_CLOUD_ROOT/bin/flame-hostcc" -j9 Image qcom/sm8150-google-flame.dtb 2>&1 | tee "$work/kbuild.log"
for f in "$out/arch/arm64/boot/Image" "$out/vmlinux.symvers" "$out/arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb"; do
    test -s "$f"
done
python3 "$here/r12-ram-gate.py" extract "$zip" "$work/base" | tee "$work/r11.log"
# Current source DTB is R7 and R11 applied only the checked TDM child. Verify
# exact reproducible transform; do not silently substitute another tree.
dtb="$out/arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb"
base=f7f9f18523a444ef4ed05e1c8a1558a545f09ad7
git -C "$repo" show "$base:scripts/check-dtb.sh" > "$work/check-dtb.sh"
bash "$work/check-dtb.sh" "$dtb" | tee "$work/dtb.log"
bash "$repo/research/flame-audio/r11/feedback-dtb.sh" "$dtb" "$work/compiled-feedback.dtb"
cmp "$work/compiled-feedback.dtb" "$work/base/sm8150-google-flame.dtb"
bash "$work/check-dtb.sh" "$work/compiled-feedback.dtb" | tee -a "$work/dtb.log"
# QEMU fixture in a fresh directory: exact src object + same RAM boot ramdisk.
mkdir -p "$work/vm/kernel/artifacts" "$work/vm/probe"
ln "$out/arch/arm64/boot/Image" "$work/vm/kernel/artifacts/Image" 2>/dev/null ||
    ln -s "$out/arch/arm64/boot/Image" "$work/vm/kernel/artifacts/Image"
ln -s "$work/base/ramdisk.gz" "$work/vm/ramdisk.gz"
for f in smoke.sh fixture.py fixture-tool.c; do
    git -C "$repo" show "$base:probe/$f" > "$work/vm/probe/$f"
done
# Local GCC sysroot relocation only for the host fixture. No source or ramdisk
# change and no persistent system-path edits; ensure exactly two replacements.
python3 - "$work/vm/probe/fixture.py" "$FLAME_TOOLCHAIN" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
old='/usr/aarch64-linux-gnu/lib/'
assert s.count(old)==2
gcc="['aarch64-linux-gnu-gcc',"
assert s.count(gcc)==1
s=s.replace(gcc,gcc+repr("--sysroot="+sys.argv[2])+",")
p.write_text(s.replace(old,sys.argv[2]+old))
PY
(
    cd "$work/vm"
    sha256sum kernel/artifacts/Image ramdisk.gz
    bash probe/smoke.sh
) 2>&1 | tee "$work/qemu.log"
# Repack only after all fixture gates succeeded and digests match.
python3 "$here/r12-ram-gate.py" pack --r11-kit "$zip" --src "$src" --out "$out" --qemu-log "$work/qemu.log" --source-manifest "$manifest" --kit "$kit" | tee "$work/pack.json"
python3 "$repo/research/flame-diagnostic/verify_ram_kit.py" --version 29 --kit "$kit"
(cd "$kit" && sha256sum -c SHA256SUMS)
