#!/usr/bin/env bash
# Tests only: pass two disposable source trees with the adjacent patches applied.
set -euo pipefail
[ "$#" -eq 5 ] || { echo "usage: $0 <drm_hwcomposer> <minigbm> <libdrm-include-dir> <NDK> <output>"; exit 2; }
here=$(cd -- "$(dirname -- "$0")" && pwd)
hwc=$(realpath -- "$1")
mini=$(realpath -- "$2")
drm=$(realpath -- "$3")
ndk=$(realpath -- "$4")
out=$(realpath -m -- "$5")
mkdir -p -- "$out"
python3 "$here/selector_test.py" "$hwc" > "$out/selector-test.cpp"
c++ -std=c++17 -Wall -Wextra -Werror "$out/selector-test.cpp" -o "$out/selector-test"
"$out/selector-test"
cc -std=gnu11 -DDRV_MSM -DQCOM_DISABLE_COMPRESSED_NV12 -Wall -Wextra -Werror \
    -Wno-unused-parameter -Wno-type-limits -ffunction-sections -fdata-sections -I"$mini" \
    -I"$drm" -I"$drm/libdrm" "$here/msm_modifier_test.c" "$mini/msm.c" \
    "$mini/drv.c" "$mini/drv_helpers.c" "$mini/drv_array_helpers.c" \
    -Wl,--wrap=drmIoctl -Wl,--gc-sections -l:libdrm.so.2 -ldl -o "$out/msm-modifier-test"
"$out/msm-modifier-test"
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
"$bin/aarch64-linux-android35-clang" -std=gnu11 -DDRV_MSM \
    -DHAS_DMABUF_SYSTEM_HEAP -DQCOM_DISABLE_COMPRESSED_NV12 -Wall -Wextra -Werror \
    -Wno-unused-parameter -I"$mini" -I"$drm" -I"$drm/libdrm" \
    -fPIC -c "$mini/msm.c" -o "$out/msm-aosp17-bionic.o"
"$bin/llvm-readelf" -h "$out/msm-aosp17-bionic.o" | grep 'AArch64'
sha256sum "$out/msm-aosp17-bionic.o"
