#!/usr/bin/env bash
set -euo pipefail
root="${FLAME_WORK_ROOT:?set FLAME_WORK_ROOT}"
source "$root/build.env"
grep -q '^FULL_BUILD_PASS ' "$root/kbuild-end.txt"
test -s "$O/vmlinux" && test -s "$O/Module.symvers" && test -s "$O/arch/arm64/boot/Image"
grep -Fx '6.18.39-4k-g3dd93d5f1d92-dirty-ashmem-rust' "$O/include/config/kernel.release"
(cd "$root/external-boot" && sha256sum -c SHA256SUMS.external-source)
kbuild -j6 M="$root/external-boot/ext" modules 2>&1 | tee "$root/kbuild-external-boot.log"
python3 "$root/verify-kernel-modules.py" 2>&1 | tee "$root/verify-kernel-modules.log"
# Verify exact output flags, actual ASHMEM implementation and symbol presence.
grep -q -- '-Zsanitizer=kcfi' "$O/rust/.kernel.o.cmd"
grep -q -- '-Zsanitizer-cfi-normalize-integers' "$O/rust/.kernel.o.cmd"
grep -q -- '-fsanitize-cfi-icall-experimental-normalize-integers' "$O/rust/helpers/.helpers.o.cmd"
test -s "$O/drivers/staging/android/ashmem.o"
llvm-nm "$O/vmlinux" | grep -i ashmem > "$root/ashmem-linked-symbols.txt"
test -s "$root/ashmem-linked-symbols.txt"
sha256sum "$O/arch/arm64/boot/Image" "$O/arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb" "$O/vmlinux" "$O/.config" "$O/Module.symvers" "$O/drivers/staging/android/ashmem.o" > "$root/final-kernel-outputs.sha256"
printf 'MODULES_AND_ABI_PASS %s\n' "$(date -Is)" > "$root/module-build-end.txt"
