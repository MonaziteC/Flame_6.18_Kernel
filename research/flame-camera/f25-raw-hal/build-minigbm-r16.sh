#!/bin/bash
# Match actual R8 minigbm's true C++21 ABI; never rewrite __ndk1 namespace.
# PUBLIC directories are public official AOSP includes; TARGET only authorized
# local actual vendor link inputs, never distributed in this source bundle.
set -euo pipefail
: "${PUBLIC:?sparse public src root}" "${MINIGBM:?ce79bbee source plus reviewed patches}" "${METADATA_HEADERS:?official Camera platform include root parent}" "${AIDL_GEN:?official mapper build common/graphics inc/src root}" "${CLANG21:?verified platform clang-21 binary}" "${CLANG_RESOURCE:?official clang21 resource directory}" "${CXX21:?official libc++21 headers with arm64 platform config}" "${NDK_BIN:?NDK r28c bin}" "${TARGET:?authorized actual target link libraries}" "${LIBSYNC:?official reference Android17 libsync.so}" "${OUT:?new output directory}"
test ! -e "$OUT"; mkdir -p "$OUT/obj";G=$MINIGBM;S=$PUBLIC;M=$METADATA_HEADERS;N=$NDK_BIN;OBJ=$OUT/obj
python3 - "$CLANG21" <<'PY'
from pathlib import Path
import hashlib,sys
p=Path(sys.argv[1]);h=hashlib.sha1(f'blob {p.stat().st_size}\0'.encode())
with p.open('rb') as i:
 while b:=i.read(1024*1024):h.update(b)
assert h.hexdigest()=='056581a619d6facd0ccba8d7f473470f03bd1d66'
PY
printf '%s  %s\n' 35f7b400dc7adaaa29dc8c21d0ecfa253df16d71befc1c2571feb023b6daa989 "$LIBSYNC" | sha256sum -c -
C_INC=(-I"$G" -I"$G/cros_gralloc" -I"$S/libdrm" -I"$S/libdrm/include/drm" -I"$S/libdrm/android" -I"$M/libcutils" -I"$S/libsystem" -I"$S/libsync" -I"$S/liblog-inc" -I"$S/libbase" -I"$S/libdmabufheap" -I"$M/libhardware" -I"$M/graphics-base" -I"$S/nativebase" -I"$S/libnativewindow" -I"$S/arect" -I"$S/binder-ndk-cpp" -I"$S/binder-ndk-ndk" -I"$S/binder-ndk-platform" -I"$AIDL_GEN/common/inc" -I"$AIDL_GEN/graphics/inc")
DEFS=(-D_FILE_OFFSET_BITS=64 -D_GNU_SOURCE=1 -DDRV_MSM -DHAS_DMABUF_SYSTEM_HEAP -DQCOM_DISABLE_COMPRESSED_NV12 -DANDROID_API_LEVEL=37)
CC=$N/aarch64-linux-android35-clang; CXX=("$CLANG21" --driver-mode=g++ --target=aarch64-linux-android35 --sysroot="$N/../sysroot" -resource-dir="$CLANG_RESOURCE")
for s in amdgpu.c backend_mock.c dma_heap.c drv.c drv_array_helpers.c drv_helpers.c dumb_driver.c i915.c mediatek.c msm.c rockchip.c vc4.c virtgpu.c virtgpu_cross_domain.c virtgpu_virgl.c xe.c;do "$CC" -fPIC -O2 -Wall -Wno-unused-parameter "${DEFS[@]}" "${C_INC[@]}" -c "$G/$s" -o "$OBJ/${s%.c}.o";done
for s in cros_gralloc_buffer cros_gralloc_driver cros_gralloc_helpers;do "${CXX[@]}" -fPIC -O2 -std=c++20 -nostdinc++ -isystem "$CXX21" -Wall -Wno-unused-parameter "${DEFS[@]}" "${C_INC[@]}" -c "$G/cros_gralloc/$s.cc" -o "$OBJ/$s.o";done
for s in BlendMode Cta861_3 Dataspace ExtendableType Smpte2086 XyColor;do "${CXX[@]}" -fPIC -O2 -std=c++20 -nostdinc++ -isystem "$CXX21" "${C_INC[@]}" -c "$AIDL_GEN/graphics/src/android/hardware/graphics/common/$s.cpp" -o "$OBJ/aidl_$s.o";done
"$N/aarch64-linux-android35-clang++" -shared -nostdlib++ -Wl,-soname,libminigbm_gralloc.so -Wl,--no-undefined "$OBJ/"*.o -Wl,--allow-shlib-undefined "$TARGET/libcutils.so" "$TARGET/libdmabufheap.so" "$TARGET/libdrm.so" "$TARGET/libgralloctypes.so" "$TARGET/libbase.so" "$TARGET/libc++.so" "$LIBSYNC" -lbinder_ndk -llog -lnativewindow -lm -ldl -o "$OUT/libminigbm_gralloc.so"
"$N/llvm-strip" --strip-unneeded "$OUT/libminigbm_gralloc.so";sha256sum "$OUT/libminigbm_gralloc.so"
