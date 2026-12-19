# V18 build handoff: Flame PixelOS 17 graphics

**Status: no matched Flame replacement graphics binaries or ready Android build workspace found.** This is a component build plan, not a desktop or shipping-package claim.

## Provenance and availability

- [Flame manifest](https://github.com/its-hecker/pixelos-flame-local-manifest/blob/78114cf3aa3dc9d6f39a1174780fda8a22f1e784/floral.xml):
  local manifest `78114cf3aa3dc9d6f39a1174780fda8a22f1e784`,
  product `custom_flame`,
  device `938cd7d973142fa13514e3b763a2c1bb7267bbfd`,
  vendor `8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4`,
  original kernel `aaaa03e40200825133d21402cad8f2a86939a778`.
  The original vendor recipe selects QTI HIDL Composer 2.4, QTI gralloc/mapper,
  and Adreno EGL/Vulkan. These are not substitutes for mainline DRM/Mesa.
- [PixelOS reference manifest](https://github.com/PixelOS-AOSP/android_manifest/blob/f6569165434bab2e0e5b342d043aa873f66515c4/default.xml)
  `f6569165434bab2e0e5b342d043aa873f66515c4`, branch `seventeen`,
  defaults to AOSP `android-17.0.0_r1` for `external/drm_hwcomposer`,
  `external/minigbm`, `external/libdrm`, and `external/mesa3d`.
  This is a candidate recipe, **not** a frozen manifest of the installed ROM:
  some non-AOSP entries still resolve moving branches, and the installed
  fingerprint/vendor build identity was not confirmed by the available logs.
  Preserve both original `repo manifest -r` and exact working changes on any
  authorized, matching build checkout.
- [Flame recipe CI](https://github.com/its-hecker/pixelos-flame-local-manifest/actions/runs/41339015155)
  ran Python validation/integration, not Soong Android builds. No artifact or
  release was listed in the recipe/device/vendor repositories. The kernel
  repository's pinned kernel, loader, and V17 ramdisk artifacts are not Android
  vendor graphics outputs. Do not substitute Coral, emulator, or unrelated
  board binaries for Flame.
- The current execution environment has no ready PixelOS checkout and only
  about 1.8 GiB available in the persistent workspace and about 10 GiB RAM at
  inspection. A fresh source sync is not viable here. Existing Android NDK
  r28c is useful for standalone witnesses, not for building the matching
  vendor APEX/HAL and its platform-private interfaces.

## Only build targets needed for the first integration

Run in an **existing prepared, authorized PixelOS checkout** after recovering its
lock, creating a separate local graphics variant, and wiring the replacement HAL
init/VINTF, product configuration, and enforcing policy as a set. Keep the
original product untouched. Use the product helper to resolve the correct lunch
release; the stock helper's last step is a full `m pixelos`, so do not run that
step for components.

```bash
repo manifest -r -o "$PWD/flame-source-lock.xml"
source build/envsetup.sh
breakfast flame userdebug
m nothing
m android.hardware.composer.hwc3-service.drm \
  com.android.hardware.graphics.composer.drm_hwcomposer \
  android.hardware.graphics.allocator-service.minigbm mapper.minigbm libdrm
```

The [Android 17 Dragonboard reference](https://android.googlesource.com/device/linaro/dragonboard/+/57c0fe532e79cfbcdc5551def280ada2ee88d3c6/shared/graphics/)
sets `$(call soong_config_set,minigbm,platform,msm)` in its device recipe;
verify this selects the MSM backend in the binary and allocator/mapper pair.
The commands establish dependency/link closure, not a runnable vendor overlay.
Build the targeted vendor staging/manifest/policy outputs as needed; the stock
framework/system images can remain intact only if VINTF, policy, signing, ABI
and library namespace checks pass against that exact source/build. Do not
disable the checks. No full ROM rebuild is needed for the first compilation or
link validation.

## Mesa is a separate build dependency

The Linaro defaults use a board-specific vendor Mesa prebuilt. Its
`TARGET_BUILD_MESA=true` branch instead expects Android Meson make glue and
Freedreno Gallium/Vulkan drivers. This is not proof that the default PixelOS
external Mesa has those targets: the exact AOSP r1 Mesa
[`875160ed32cc5bc32777fa04870a0a57ed38c987`](https://android.googlesource.com/platform/external/mesa3d/+/refs/tags/android-17.0.0_r1)
Soong entry is focused on virtgpu/Gfxstream; `android/Android.mk` returned
404 at that commit. Do not add unsupported module names to the Flame product
until an appropriate source integration is pinned. For a legitimate source
fallback, pin upstream Mesa with its
[Android Meson glue](https://android.googlesource.com/platform/external/mesa3d/+/refs/tags/upstream-mesa-26.1.0/android/)
in the separate product/worktree, compile/link it with the matched
Android headers and libraries and explicitly select the MSM kernel backend (not
KGSL). Only after those rules exist, use component targets such as
`m libGLES_mesa libEGL_mesa libGLESv2_mesa libgallium_dri libglapi vulkan.freedreno`
from the matching product, accepting only module names actually supplied by the
pinned glue. Evaluate GLES vs. Vulkan RenderEngine and keep both system and
vendor consumers on a compatible path. Validate AArch64 ELF, allowed
`DT_NEEDED`/ABI, matched APEX signature, VINTF and device behavior before
combining with the boot kit. A stand-alone NDK Mesa build is not a tested
drop-in composer/allocator or proof of Android desktop.

If no matched build host is available, continue the kernel KMS/PRIME witness
and source-side ABI gating independently; do not publish a graphics test
package as a desktop build. Keep proprietary vendor inputs private.
