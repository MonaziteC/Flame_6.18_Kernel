#!/usr/bin/env bash
set -euo pipefail
cd "$1"
for pair in minigbm:ce79bbee67b3e2ea7abb110e1415e9ceceaa6471 libdrm:12b44e2c3b5186a7e84a5f21830b077cb8587861 drm_hwcomposer:87daba89b05fabc7f1e9316e3f283f19fd0c45cd; do
    test "$(git -C "${pair%:*}" rev-parse HEAD)" = "${pair#*:}"
done
grep -nE 'property_|ALOG|android_log|minigbm.debug|compression' minigbm/{backend_mock,drv,drv_helpers,dma_heap}.c
sed -n '237,301p' minigbm/msm.c
grep -nE '#include|ALOG|TRACE' drm_hwcomposer/{utils/{fd.*,log.h},drm/DrmProperty.*}
sed -n "38,100p;150,201p;301,325p" minigbm/msm.c
grep -nE "get_combination|drv_create|drv_bo_create|drv_bo_get_|BO_USE_(RENDERING|SCANOUT|LINEAR)|drv_get_os_option" minigbm/drv.h
grep -nE "drmGetVersion|drmIoctl|backend_msm|drv_get_os_option|compression" minigbm/drv.c
grep -nE "#include" drm_hwcomposer/drm/DrmUnique.h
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
cc="$bin/aarch64-linux-android31-clang"
flags=(-Ilibdrm/android -Ibridge -O2 -fPIC -D_GNU_SOURCE -Ilibdrm -Ilibdrm/include/drm -Wl,--no-undefined)
"$cc" "${flags[@]}" -shared -DMAJOR_IN_SYSMACROS -DHAVE_VISIBILITY -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 \
    libdrm/xf86drm{,Mode,Hash,Random,SL}.c -Wl,-soname,libdrm.so -o libdrm.so -llog
"$cc" "${flags[@]}" -shared -DDRV_MSM -DHAS_DMABUF_SYSTEM_HEAP -DQCOM_DISABLE_COMPRESSED_NV12 -Iminigbm minigbm/{amdgpu,backend_mock,drv,drv_helpers,drv_array_helpers,dma_heap,msm,dumb_driver,gbm,gbm_helpers,minigbm_helpers,i915,mediatek,rockchip,vc4,virtgpu,virtgpu_cross_domain,virtgpu_virgl,xe}.c \
    -L. -ldrm -llog -Wl,-soname,libgbm.so -o libgbm.so
readelf -d libgbm.so | grep NEEDED

"$bin/aarch64-linux-android31-clang++" "${flags[@]}" -std=c++20 -Idrm_hwcomposer -shared \
    drm_hwcomposer/utils/fd.cpp drm_hwcomposer/drm/DrmProperty.cpp -L. -ldrm -llog -static-libstdc++ -o libcomposer-properties.so
