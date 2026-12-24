#!/usr/bin/env bash
# Test pinned sources, not a phone build. No product blobs, authentication code or device data.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
temp=$(mktemp -d "${RUNNER_TEMP:-/tmp}/flame-display-profile.XXXXXXXX")
mkdir -p "$temp/device/google" "$temp/external" "$temp/output"
checkout() {
    local url="$1" ref="$2" path="$3" rev="$4"
    git init -q "$path"
    git -C "$path" -c http.version=HTTP/1.1 fetch --quiet --depth=1 --no-tags "$url" "$ref"
    git -C "$path" checkout -q --detach FETCH_HEAD
    test "$(git -C "$path" rev-parse HEAD)" = "$rev"
}
flame=938cd7d973142fa13514e3b763a2c1bb7267bbfd
checkout https://github.com/its-hecker/pixelos_android_device_google_coral.git "$flame" "$temp/device/google/coral" "$flame"
for pair in drm_hwcomposer:87daba89b05fabc7f1e9316e3f283f19fd0c45cd minigbm:ce79bbee67b3e2ea7abb110e1415e9ceceaa6471 libdrm:12b44e2c3b5186a7e84a5f21830b077cb8587861; do
    project=${pair%%:*}
    checkout "https://android.googlesource.com/platform/external/$project" refs/tags/android-17.0.0_r1 "$temp/external/$project" "${pair#*:}"
done
# Test the separate product variant; verify init and non-graphics VINTF are unchanged.
product="$here/android17-split/flame-product"
git -C "$temp/device/google/coral" worktree add -q --detach "$temp/product-device" HEAD
git -C "$temp/product-device" apply "$product/0003-flame-source-product.patch"
python3 "$product/verify_flame_device.py" "$temp/product-device"
for key in drmpp gralloc4 gralloc_handle_has_reserved_size; do
    grep -Fxq "\$(call soong_config_set,qtidisplay,$key,true)" "$temp/product-device/device-common.mk"
done
bash "$here/selective_profile.sh" apply "$temp"
bash "$here/selective_profile.sh" verify "$temp"
# Host uses distro libdrm.so.2; cross-compilation must never pick up glibc
# headers from the host. Stage only the DRM ABI headers from the verified tree.
drm="$temp/external/libdrm"
inc="$temp/drm-include"
mkdir -p "$inc"
cp "$drm"/xf86drm{,Mode}.h "$drm"/include/drm/{drm,drm_fourcc,drm_mode,msm_drm}.h "$inc/"
ndk="${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}"
test -d "$ndk/toolchains/llvm/prebuilt/linux-x86_64"
bash "$here/android17-split/run_host_checks.sh" "$temp/external/drm_hwcomposer" "$temp/external/minigbm" \
     "$inc" "$ndk" "$temp/output"
# The retained 32-bit vendor clients still need the 32-bit allocation backend.
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
gbm="$temp/external/minigbm"
"$bin/armv7a-linux-androideabi35-clang" -std=gnu11 -DDRV_MSM \
    -DHAS_DMABUF_SYSTEM_HEAP -DQCOM_DISABLE_COMPRESSED_NV12 -Wall -Wextra -Werror \
    -Wno-unused-parameter -I"$gbm" -I"$inc" -fPIC -c "$gbm/msm.c" -o "$temp/output/msm-bionic-arm.o"
"$bin/llvm-readelf" -h "$temp/output/msm-bionic-arm.o" | grep -E 'Machine:[[:space:]]+ARM$'
sha256sum "$temp/output/msm-bionic-arm.o"
