#!/usr/bin/env bash
# Standalone native link check; NOT the Soong HAL/service or a deployable image.
set -euo pipefail
if [ "$#" -ne 7 ]; then
    echo "Usage: $0 <patched-minigbm> <AOSP-properties.cpp> <cutils-include> <liblog-include> <Bionic-libdrm-prefix> <NDK> <out>"
    exit 2
fi
src=$(realpath -- "$1")
props=$(realpath -- "$2")
cutils=$(realpath -- "$3")
log=$(realpath -- "$4")
drm=$(realpath -- "$5")
ndk=$(realpath -- "$6")
out=$(realpath -m -- "$7")
mkdir -p -- "$out"
b="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"

# Link exactly the property reader from libcutils source into this isolated
# check against real Bionic. Keep it hidden; do not generate a libcutils DSO.
python3 - "$props" "$out" <<'PY'
from pathlib import Path
import re
import sys

text = Path(sys.argv[1]).read_text()
matches = list(re.finditer(r'^int property_get\([^{]+\{.*?^\}', text, re.S | re.M))
assert len(matches) == 1
getter = matches[0].group()
assert '__system_property_get(key, value)' in getter
license_text = text[:text.index('#include')]
(Path(sys.argv[2]) / 'aosp-cutils-bionic-getter.c').write_text(
    license_text + '#include <stdio.h>\n#include <string.h>\n'
    '#include <cutils/properties.h>\n' + getter + '\n'
)
PY

c=("$b/aarch64-linux-android35-clang" -std=gnu11 -D_GNU_SOURCE=1 -DDRV_MSM
    -DHAS_DMABUF_SYSTEM_HEAP -DQCOM_DISABLE_COMPRESSED_NV12 -I"$cutils" -I"$log"
    -I"$src" -I"$drm/include" -I"$drm/include/libdrm" -O2 -fPIC
    -ffunction-sections -fdata-sections)
"${c[@]}" -fvisibility=hidden -c "$out/aosp-cutils-bionic-getter.c" -o "$out/aosp-cutils-bionic-getter.o"
objs=()
for s in drv drv_array_helpers drv_helpers backend_mock msm dma_heap dumb_driver gbm \
         gbm_helpers minigbm_helpers virtgpu virtgpu_cross_domain virtgpu_virgl; do
    "${c[@]}" -c "$src/$s.c" -o "$out/a17-$s.o"
    objs+=("$out/a17-$s.o")
done
so="$out/libgbm-a17-msm-bionic-linkcheck.so"
"$b/aarch64-linux-android35-clang" -shared -Wl,-z,defs -Wl,--gc-sections \
    -Wl,-soname,libgbm.so "${objs[@]}" "$out/aosp-cutils-bionic-getter.o" \
    -L"$drm/lib" -ldrm -llog -ldl -o "$so"
"$b/llvm-readelf" -h -d --dyn-syms "$so" > "$out/libgbm-elf-audit.txt"
audit="$out/libgbm-elf-audit.txt"
grep -q 'Machine:.*AArch64' "$audit"
grep -q 'SONAME.*\[libgbm.so\]' "$audit"
for needed in libdrm liblog libdl libc; do
    grep -Fq "Shared library: [$needed.so]" "$audit"
done
if grep -Eq 'libcutils.so|RPATH|RUNPATH|TEXTREL' "$audit"; then
    echo 'Unexpected dynamic dependency or namespace override'; exit 1
fi
grep -q 'UND __system_property_get@LIBC' "$audit"
grep -q 'GLOBAL .* gbm_bo_create_with_modifiers$' "$audit"
sha256sum "$so"
