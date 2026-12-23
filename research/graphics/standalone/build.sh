#!/usr/bin/env bash
set -euo pipefail
cd "$1"
for pair in minigbm:ce79bbee67b3e2ea7abb110e1415e9ceceaa6471 libdrm:12b44e2c3b5186a7e84a5f21830b077cb8587861 drm_hwcomposer:87daba89b05fabc7f1e9316e3f283f19fd0c45cd; do
    test "$(git -C "${pair%:*}" rev-parse HEAD)" = "${pair#*:}"
done
sed -n '44,64p;90,121p' libdrm/Android.bp
sed -n '72,121p' minigbm/Android.bp
sed -n '80,196p' minigbm/cros_gralloc/cros_gralloc_driver.cc
sed -n '42,103p' drm_hwcomposer/drm/ResourceManager.cpp
sed -n '40,85p;180,213p' drm_hwcomposer/Android.bp
grep -nE 'modifier|linear|UBWC|SCANOUT|format|MSM_PARAM' minigbm/msm.c
grep -nE 'include|DRM_IOCTL|drmMode' drm_hwcomposer/drm/{DrmMode,DrmProperty,DrmFbImporter}.cpp || true
ndk=$(find "$ANDROID_HOME/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
cc="$bin/aarch64-linux-android31-clang"
flags=(-O2 -fPIC -D_GNU_SOURCE -Ilibdrm -Ilibdrm/include/drm -Wl,--no-undefined)
"$cc" "${flags[@]}" -shared -DMAJOR_IN_SYSMACROS -DHAVE_VISIBILITY -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 \
    libdrm/xf86drm{,Mode,Hash,Random,SL}.c -Wl,-soname,libdrm.so -o libdrm.so -llog
"$cc" "${flags[@]}" -shared -DDRV_MSM -Iminigbm minigbm/{drv,drv_helpers,drv_array_helpers,dma_heap,msm,dumb_driver,gbm,gbm_helpers,minigbm_helpers}.c \
    -L. -ldrm -llog -Wl,-soname,libgbm.so -o libgbm.so
readelf -d libgbm.so | grep NEEDED
