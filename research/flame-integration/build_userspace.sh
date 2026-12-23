#!/usr/bin/env bash
# Build only userspace from an already patched, isolated PixelOS checkout.
# No downloads, boot image packaging, device writes or signing-key overrides.
set -eo pipefail
here=$(cd "$(dirname "$0")" && pwd)
top=$(cd "${1:?PixelOS tree required}" && pwd)
release=${2:?PixelOS release configuration required}
[[ $release =~ ^[a-zA-Z0-9_]+$ ]] || exit 2
cd "$top"
test -f build/envsetup.sh
device=device/google/coral
vendor=vendor/google/flame
verify_patch() {
    local repo=$1 expected=$2 patch=$3
    test "$(git -C "$repo" rev-parse HEAD)" = "$expected"
    git -C "$repo" apply --reverse --check "$here/$patch"
}
verify_patch "$device" 938cd7d973142fa13514e3b763a2c1bb7267bbfd flame-drm.patch
verify_patch "$vendor" 8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4 flame-vendor-drm.patch
verify_patch external/minigbm ce79bbee67b3e2ea7abb110e1415e9ceceaa6471 flame-scanout.patch
verify_patch system/memory/libion abd899da1a42064c66067bc84f427bf27edd81f9 flame-ion.patch
grep -Fq 'true: ["ion_legacy.c"]' system/memory/libion/Android.bp
source build/envsetup.sh
lunch "custom_flame-$release-userdebug"
test "$TARGET_PRODUCT" = custom_flame
test "$(get_build_var TARGET_DEVICE)" = flame
test "$(get_build_var TARGET_ARCH)" = arm64
test "$(get_build_var TARGET_2ND_ARCH)" = arm
out=$(get_build_var PRODUCT_OUT)
test -n "$out"
m com.android.hardware.graphics.composer.drm_hwcomposer \
  android.hardware.graphics.allocator-service.minigbm mapper.minigbm \
  libGLES_mesa libEGL_mesa libGLESv1_CM_mesa libGLESv2_mesa libgallium_dri libglapi vulkan.freedreno \
  libion qseecomd citadeld android.hardware.keymaster@4.0-service-qti \
  android.hardware.keymaster@4.1-service.citadel wait_for_strongbox
m FlameGraphicsTest FlameHardwareKeyTest
m systemimage systemextimage productimage vendorimage check-vintf-all
for part in system system_ext product vendor; do
    test -s "$out/$part.img"
done
status=0
python3 "$here/vendor_abi.py" --product-out "$out" || status=1
python3 "$here/../graphics/audit_flame_graphics.py" "$out" || status=1
exit "$status"
