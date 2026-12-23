#!/usr/bin/env bash
# Verify that the two product HALs share the gralloc implementation and the
# same native_handle layout on both Android client architectures.
set -euo pipefail
cd "$1"
g=minigbm/cros_gralloc
grep -F 'name: "android.hardware.graphics.allocator-service.minigbm"' "$g/aidl/Android.bp"
grep -F 'name: "mapper.minigbm"' "$g/mapper_stablec/Android.bp"
grep -F '"libminigbm_gralloc"' "$g/aidl/Android.bp" "$g/mapper_stablec/Android.bp"
grep -F 'render_nodes_fmt' "$g/cros_gralloc_driver.cc"
grep -F 'vendor.minigbm.debug' minigbm/drv.c
grep -F 'path_pattern = "/dev/dri/card%"' drm_hwcomposer/drm/ResourceManager.cpp
mkdir -p platform/cutils
curl -fsSL --retry 3 'https://android.googlesource.com/platform/system/core/+/refs/tags/android-17.0.0_r1/libcutils/include/cutils/native_handle.h?format=TEXT' | base64 -d > platform/cutils/native_handle.h
cat > layout.cpp <<'CPP'
#include "cros_gralloc_handle.h"
static_assert(sizeof(native_handle_t)==12);
static_assert((sizeof(cros_gralloc_handle)-sizeof(native_handle_t))%sizeof(int)==0);
unsigned handle_size() {return sizeof(cros_gralloc_handle);}
CPP
ndk=$(find "$ANDROID_HOME/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
for triple in aarch64-linux-android armv7a-linux-androideabi; do
    "$bin/${triple}31-clang++" -std=c++17 -Iplatform -I"$g" -Iminigbm -Ilibdrm -Ilibdrm/include/drm \
        -Xclang -fdump-record-layouts -c layout.cpp -o "$triple.o" > "$triple.txt"
    sed -n '/^ *0 | struct cros_gralloc_handle$/,/sizeof=/p' "$triple.txt" > "$triple.layout"
    grep -q 'sizeof=' "$triple.layout"
done
cat aarch64-linux-android.layout
diff -u aarch64-linux-android.layout armv7a-linux-androideabi.layout
