#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$1"
mkdir -p bridge/cutils bridge/log
cat > bridge/log/log.h <<'HEADER'
#pragma once
#include <android/log.h>
#ifndef LOG_TAG
#define LOG_TAG "FlameDRM"
#endif
#define ALOGE(...) ((void)__android_log_print(ANDROID_LOG_ERROR,LOG_TAG,__VA_ARGS__))
#define ALOGW(...) ((void)__android_log_print(ANDROID_LOG_WARN,LOG_TAG,__VA_ARGS__))
#define ALOGI(...) ((void)__android_log_print(ANDROID_LOG_INFO,LOG_TAG,__VA_ARGS__))
#define ALOGD(...) ((void)__android_log_print(ANDROID_LOG_DEBUG,LOG_TAG,__VA_ARGS__))
#define ALOGV(...) ((void)__android_log_print(ANDROID_LOG_VERBOSE,LOG_TAG,__VA_ARGS__))
#define ALOGE_IF(cond,...) do { if (cond) ALOGE(__VA_ARGS__); } while(0)
HEADER
cp bridge/log/log.h bridge/cutils/log.h
cat > bridge/cutils/properties.h <<'HEADER'
#pragma once
#include <sys/system_properties.h>
#include <string.h>
#define PROPERTY_VALUE_MAX PROP_VALUE_MAX
static inline int property_get(const char *name, char *value, const char *fallback) {
    int len=__system_property_get(name,value);
    if (len || !fallback) return len;
    return strlcpy(value,fallback,PROP_VALUE_MAX);
}
HEADER
ndk=$(find "$ANDROID_HOME/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
flags=(-Ilibdrm/android -Ibridge -O2 -fPIC -D_GNU_SOURCE -Ilibdrm -Ilibdrm/include/drm -Wl,--no-undefined)
drm=(-DMAJOR_IN_SYSMACROS -DHAVE_VISIBILITY -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 libdrm/xf86drm{,Mode,Hash,Random,SL}.c)
gbm=(-DDRV_MSM -DHAS_DMABUF_SYSTEM_HEAP -DQCOM_DISABLE_COMPRESSED_NV12 -Iminigbm minigbm/{amdgpu,backend_mock,drv,drv_helpers,drv_array_helpers,dma_heap,msm,dumb_driver,gbm,gbm_helpers,minigbm_helpers,i915,mediatek,rockchip,vc4,virtgpu,virtgpu_cross_domain,virtgpu_virgl,xe}.c)
if ! command -v qemu-aarch64 >/dev/null; then
    sudo apt-get update -qq
    sudo apt-get install -y qemu-user
fi
"$bin/aarch64-linux-android31-clang" "${flags[@]}" -static -DORIGINAL_BACKEND "${drm[@]}" "${gbm[@]}" "$here/msm_layout.c" \
    -Wl,--wrap=drmGetVersion,--wrap=drv_get_os_option,--wrap=drmIoctl -lm -o original
timeout 20s qemu-aarch64 ./original
git -C minigbm apply "$here/../../flame-integration/flame-scanout.patch"
for abi in arm64 arm; do
    triple=aarch64-linux-android
    emulator=qemu-aarch64
    if [[ $abi == arm ]]; then
        triple=armv7a-linux-androideabi
        emulator=qemu-arm
    fi
    cc="$bin/${triple}31-clang"
    mkdir -p "$abi"
    "$cc" "${flags[@]}" -shared "${drm[@]}" -Wl,-soname,libdrm.so -o "$abi/libdrm.so" -llog
    "$cc" "${flags[@]}" -shared "${gbm[@]}" -L"$abi" -ldrm -llog -Wl,-soname,libgbm.so -o "$abi/libgbm.so"
    "${cc}++" "${flags[@]}" -std=c++17 -Idrm_hwcomposer -shared \
        drm_hwcomposer/utils/fd.cpp drm_hwcomposer/drm/DrmProperty.cpp -L"$abi" -ldrm -llog -static-libstdc++ -o "$abi/libcomposer-properties.so"
    readelf -h "$abi/libgbm.so" | grep Machine
    readelf -d "$abi/libgbm.so" | grep NEEDED
    "$cc" "${flags[@]}" -static "${drm[@]}" "${gbm[@]}" "$here/msm_layout.c" \
        -Wl,--wrap=drmGetVersion,--wrap=drv_get_os_option,--wrap=drmIoctl -lm -o "$abi/msm-layout"
    timeout 20s "$emulator" "$abi/msm-layout"
    timeout 20s "$emulator" "$abi/msm-layout" nocompression
done
