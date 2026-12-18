# V18 MSM render / simpledrm scanout Android 17 profile

This is production-source integration for a separate Android engineering
product. It does not modify the stock product or the V18 ramdisk. No phone
boot, real Qualcomm rendering, AIDL registration or desktop has been verified.

The two DRM roles are deliberately separate:

* Android composer selects an actual KMS device whose kernel DRM name is
  exactly `simpledrm`. The new opt-in `driver:` selector checks the traditional
  primary range used by Flame (card0–card63) without stopping at a hole.
  Each match still goes through existing CRTC/encoder/connector and atomic
  setup, including existing master requirements. Direct paths and the
  wildcard have their previous semantics. No CPU copying or fence shim was
  added. The existing framebuffer importer uses real PRIME on the display
  device and ordinary ADDFB2 for an explicitly linear buffer.
* The AOSP minigbm MSM backend still discovers render nodes first (in this
  profile it must identify the actual MSM backend). Its existing
  `vendor.minigbm.debug=nocompression` property gives the normal
  RGBA/SCANOUT allocation a linear MSM GEM. The patch also fixes its explicit
  modifier entry point in that mode: provide LINEAR only when LINEAR was in
  the supplied list, otherwise return EINVAL before the GEM request.
  Normal compression-enabled products retain their existing behavior.
  Protected content is not changed or qualified by this engineering profile.

## Build path

Use a matching PixelOS/AOSP Android 17 product tree, not an NDK-only checkout.
The patches were applied to Google
[drm_hwcomposer `87daba89b05fabc7f1e9316e3f283f19fd0c45cd`](https://android.googlesource.com/platform/external/drm_hwcomposer/+/87daba89b05fabc7f1e9316e3f283f19fd0c45cd/)
and
[minigbm `android-17.0.0_r1`](https://android.googlesource.com/platform/external/minigbm/+/refs/tags/android-17.0.0_r1/).
Unmodified `msm.c` SHA-256:
`0c62535bc940ef69207606c1ffa0326f74fdb6a02248d5c818a34c273a58f080`.

From the Android source root, with an absolute path to this directory:

```sh
git -C external/drm_hwcomposer apply --check "$split/0001-composer-select-kms-driver.patch"
git -C external/minigbm apply --check "$split/0002-minigbm-msm-strict-linear.patch"
git -C external/drm_hwcomposer apply "$split/0001-composer-select-kms-driver.patch"
git -C external/minigbm apply "$split/0002-minigbm-msm-strict-linear.patch"
```

Import `flame-simpledrm.mk` only into the separate Flame product, replacing
the old QTI graphics services/properties/VINTF entries together. Use the
matching Mesa MSM build separately with genuine Mapper5 support, and the
V18 ABGR8888 simpledrm kernel patch. Do not install alongside duplicate
default HALs. Build the vendor APEX, allocator and mapper with the product's
normal Soong and signing process:

```sh
m com.android.hardware.graphics.composer.drm_hwcomposer \
  android.hardware.graphics.allocator-service.minigbm mapper.minigbm
```

A full test build still needs the real platform Android 17 libraries, stable
AIDL outputs, keys, property access policy/labels, vendor graphics product
and enforcing VINTF check. If an existing permission prevents either HAL
from accessing its real service/device, report that failure; do not weaken
security policy, keys or file permissions. No test output is a replacement
HAL or an installable Android image.

## Local verification

`run_host_checks.sh` takes the two patched throwaway source trees,
the libdrm include directory, NDK r28c and an output directory. The KMS
test compiles the exact changed selector and capability-check code with
test FD responses; the minigbm test compiles the actual MSM implementation
and functions it calls, with only GEM creation intercepted. No kernel GPU
allocation or successful user-visible presentation is implied.

The actual modified MSM source also compiled against Android NDK r28c
Bionic headers with the production MSM, system DMA-BUF heap and NV12
policy flags. Its ARM64 relocatable object SHA-256 is
`d52bd908d8f0b00f7bc058a558381f28829999861e501e0f946fb77907225533`.
The object does not provide a Binder allocator or Mapper5.

Both host checks passed (9 KMS selection cases and 9 MSM format/layout cases).
All 13 switchable minigbm core/GBM sources also compiled and linked into a
standalone AArch64 Bionic `libgbm.so` under `-z defs`. For this isolated check
only, the verbatim AOSP `property_get` function is linked privately and
uses the real `__system_property_get@LIBC`; no libcutils stand-in, test hooks
or hardcoded property values are shipped. Runtime dependencies are
`libdrm.so`, `liblog.so`, `libdl.so` and `libc.so`. Production Soong still
links the real platform libcutils and supplies the dependencies described
above.

Use `link_bionic_gbm.sh` with the patched minigbm source, Android 17
`system/core/libcutils/properties.cpp`, the libcutils and liblog header trees,
the ARM64 Bionic libdrm prefix and the NDK. Libdrm 2.4.131 and NDK r28c were
used in the verified build. The library's SHA-256 was
`9f764741aa81ce95c4e6098b6a8cd24901c73a6d54a6e63c5e172e520200e285`.
This isolated GBM component is not a build of the AIDL allocator service,
Composer APEX, Mapper5, vendor partition or bootable PixelOS system.
