# Flame V18: Android graphics bring-up (not a bootable release)

**Current result:** the vendor/userspace side of the proposed mainline stack is
absent, not just misconfigured. V17 does not contain a replacement graphics
stack. No HWC tombstone or graphics-buffer trace identifies the precise
instruction that caused its SIGSEGV. No desktop has been verified.

## What has actually been established

* The temporary boot kit at `6058807f73a7225b49195cd7276b4e4c64db4e5d`
  contains the ARM64 kernel and a small first-stage ramdisk, binds the phone's
  existing, read-only system/product/system_ext/vendor trees, and execs their
  Android init. It does not build or ship a vendor graphics HAL. It stages
  A640 firmware; that does not implement KGSL for the old Adreno libraries.
* The final Flame DT override disables MDSS, retains the bootloader's
  1080×2280, 4320-byte-stride ARGB simple framebuffer, and leaves the GPU and
  GMU enabled. A visible kernel console confirms neither KMS DMA-BUF import nor
  a functioning Android display. Keep the known visible path until a native
  panel driver for `lg,nt37280-lh568wf3-ed01`, clocks/regulators and a safe
  takeover have actually been validated.
* [Flame device manifest](https://github.com/its-hecker/pixelos-flame-local-manifest/blob/main/floral.xml)
  pins [Flame product](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/938cd7d973142fa13514e3b763a2c1bb7267bbfd/device-common.mk).
  Its display stanza builds QTI composer 2.4, QTI mapper 3/4, gralloc.qcom,
  hwcomposer.qcom and QTI allocator; [properties](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/938cd7d973142fa13514e3b763a2c1bb7267bbfd/vendor.prop)
  select qcom/adreno. Its device manifest also advertises QTI-private interfaces.
* The [QTI service](https://github.com/LineageOS/android_hardware_qcom_sm8150_display/blob/lineage-24.0/composer/service.cpp)
  loads a conventional HWC module through the HIDL wrapper. The AOSP loader
  tries the old gralloc framebuffer adapter only if **module lookup fails**, not
  if the loaded HWC dies or its open callback fails. AOSP 2.4 also requires
  vsync-period and config-with-constraints functions. A missing property,
  forcing GPU composition, a raw framebuffer photograph, or suppressing service
  restarts does not establish Android presentation.

## Candidate, version-locked product integration

The PixelOS manifest at `c16cfd0c95c5c3d7f5f2ef85b5b3140787db2035` uses
AOSP `android-17.0.0_r1` for these projects. The [matching Linaro integration](https://android.googlesource.com/device/linaro/dragonboard/+/57c0fe532e79cfbcdc5551def280ada2ee88d3c6/shared/graphics/)
gives concrete targets, **not** evidence that the dragonboard scanout path
works on Flame:

| Layer | Android 17 target or setting |
| --- | --- |
| Composer | Vendor APEX `com.android.hardware.graphics.composer.drm_hwcomposer`; AIDL `android.hardware.graphics.composer3.IComposer/default`, manifest version 5 |
| Memory | `$(call soong_config_set,minigbm,platform,msm)`; `android.hardware.graphics.allocator-service.minigbm`, AIDL allocator v3; `mapper.minigbm`, stable-C mapper 5.0, `ro.hardware.gralloc=minigbm` |
| Rendering | Mesa `libGLES_mesa libEGL_mesa libGLESv1_CM_mesa libGLESv2_mesa libgallium_dri libglapi vulkan.freedreno`; Gallium and Vulkan drivers `freedreno`; `ro.hardware.egl=mesa`, `ro.hardware.vulkan=freedreno` |

In a matching PixelOS product checkout create a *separate* bring-up variant.
Replace the QTI display product stanza, graphics properties, stale HIDL
declarations, and competing graphics-service init fragments together. Keep
unrelated device configuration, density, rotation, security policy and keys
unchanged. Do not inherit the whole dragonboard product or merely delete blobs.
Audit all private QTI display/mapper/allocator clients (including camera and
display config) before making any compatibility claim. Do not advertise a HAL
that cannot be served. Validate VINTF matrices and framework HAL fallback.
A full matching product build and staged vendor artifacts are required; this
tiny kernel repository and the two boot images do not supply them.

For the bring-up tree after product configuration, first build the three exact
HAL targets and Mesa modules above with Soong; then build the complete product
and check VINTF compatibility and dependency/linker namespace closure on the
actual output. Use the release's own artifact signing/verification process.
Run from this repository:

```
python3 -m unittest discover -s research/graphics -p 'test_*.py'
python3 research/graphics/audit_flame_graphics.py /path/to/out/target/product/flame
```

The second check rejects missing/wrong-architecture HALs, stale QTI graphics
properties/init/HIDL entries and an absent DRM composer APEX. It is a **staging
precheck only**: it does not authenticate the APEX, validate the payload ABI,
execute a HAL, or claim a visible frame. The unit tests use synthetic fixtures.

## Gates before a test package can claim a desktop

1. On the real Flame, enumerate DRM nodes by driver/capability (not card
   number). minigbm probes render nodes before card nodes. With MDSS off,
   prove the separate MSM render and simpledrm scanout path works. Use an
   unprotected linear minigbm buffer: render with Mesa, export/import PRIME
   across devices, validate mode/plane format and pitch, commit TEST_ONLY then
   real atomic scanout; verify actual pixels, fence signal and reuse across
   successive frames. For protected buffers fail closed; never copy them to CPU.
   AOSP [DRM composer](https://android.googlesource.com/platform/external/drm_hwcomposer/+/87daba89b05fabc7f1e9316e3f283f19fd0c45cd/drm/DrmCrtc.cpp)
   rejects CRTCs without ACTIVE, MODE_ID or OUT_FENCE_PTR. Do not replace an
   unsupported fence with a fabricated success.
2. If that split path fails, identify the exact format/modifier/fence/import
   failure first. Qualify a native MDSS/panel driver separately in a temporary
   boot image with a recovery route; do not guess by toggling the final DTS
   line. Do not assume the desktop is reachable via a QCOM-specific EGL.
3. In enforcing Android, prove APEX activation and signatures, allocator and
   composer registration, a stable SurfaceFlinger, successful boot animation
   handoff, `sys.boot_completed=1`, a focused/resumed HOME activity and
   changing **physical** output in response to input. A boot-complete property
   alone, successful kernel build, console, or a synthetic test does not pass.
4. No automatic flash, security-policy bypass, key substitution, blanket
   device permission changes, or data erasure. Stop if the required userland,
   artifact validation, secure services or actual display cannot be verified.

### Native MDSS fallback: isolated panel module staging

There is an exact [LG NT37280 Flame driver](https://gitlab.nura.eco/soc/qualcomm-sm8150/linux/-/blob/8e126dbc4044ef2cec3ebe5754ddb05faa554af6/drivers/gpu/drm/panel/panel-lg-nt37280-lh568wf3-ed01.c)
in the downstream SM8150 7.0 tree. The driver matches the Flame DT compatible
and 1080×2280 panel; the 6.18 kernel currently shipped in V17 keeps MDSS disabled.
Against the pinned 6.18 image's own config and Module.symvers, plus its exact
DSI header, the compile-stage checker found 23 compatible call names. This is
only a prerequisite check, not a module build, probe, or proof of power
sequencing, DSI/DSC operation or Android output.

In an initialized Kbuild checkout of ACK `3dd93d5`, with its own prepared
output and V17's pinned artifact directory, stage the exact source separately:

```sh
python3 research/graphics/stage_native_panel.py panel-lg-nt37280-lh568wf3-ed01.c \
  kernel/artifacts common/include/drm/drm_mipi_dsi.h /absolute/new-panel-stage
make -C common ARCH=arm64 LLVM=1 O=/absolute/prepared-ack-out \
  M=/absolute/new-panel-stage modules
```

Keep this isolated: do not add it to the default ramdisk, enable MDSS in the
normal DT, disable module verification, or assume it is compatible because it
compiles. It is a fallback if the split MSM render / simpledrm scanout path
cannot be completed. The upstream prepare error exits after PPS/compression
failures also need unwind review before deliberately exercising it on a device.

## Proven simpledrm format gap; experimental kernel fix

The exact V17 ACK pinned at `3dd93d5f1d922d5aa97103f2322c46b724c62e17`
already supports these source paths; do not fake them:

- `simpledrm.c` uses ATOMIC/GEM/MODESET, shmem PRIME import and the
  sysfb helper. The import defers CPU mapping to the shared DMA-BUF buffer;
  `drm_sysfb_modeset.c` wraps copying in real DMA-BUF CPU-access calls.
- `drm_crtc.c` registers `OUT_FENCE_PTR` for atomic CRTCs. The atomic
  helper notifies event/fence completion after its CPU plane update for a
  CRTC without hardware vblank. A signaled fence is not an optical or
  color-fidelity test. The matching AOSP VSyncWorker also has an explicit
  clock-based fallback when wait-for-vblank is unavailable.
- The current `a8r8g8b8` DT is advertised to KMS users as XRGB8888 only.
  AOSP 17 SurfaceFlinger RenderSurface defaults its client target to
  RGBA_8888; minigbm translates this to ABGR8888. AOSP drm_hwcomposer
  tests the exact fourcc, not just bit depth. For the simpledrm profile
  force `vendor.minigbm.debug=nocompression` when building the matching
  product; simpledrm uses only LINEAR. Audit actual buffer metadata to
  establish the format chosen on the built product.

The adjacent `0001-simpledrm-accept-android-linear-abgr8888.patch` allows
ABGR8888 only for simpledrm backed by XRGB8888 or ARGB8888 scanout. Reuses
the exact upstream little-endian channel conversion: red/blue swap, no
re-premultiplication, opaque output. No new modifier, DRM fence, kernel
ABI, SELinux or secure-buffer path. Includes KUnit case for row padding,
clipped data, distinct channels, and nonopaque inputs with both destinations.
This is a candidate patch, not installed by default. Apply only to the
pinned ACK source before building a separate experiment; run the
drm_format_helper_test suite in a kernel with KUnit enabled. Do not assume
the matrix/table alone proves Android works. On a host, run
`python3 research/graphics/verify_kernel_patch.py /path/to/pinned-ACK` to
check patch applicability and the pinned RGB converter. This is not KUnit.

## Internal KMS witness, not a user test image

Build `kms_witness.c` using an Android NDK with Linux DRM UAPI
headers (verified with r28c):
```
"$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang" \
   -std=c11 -O2 -static -Wall -Wextra -Werror kms_witness.c -o kms-witness
```
The executable requires an authorized engineering bench, identified MSM render
and simpledrm primary nodes, an existing 1080×2280 active scanout, and
available DRM master. Do not interrupt a running SurfaceFlinger or give this to
the end user. By default it creates two new unprotected linear GEM objects,
maps/fills them without reading any existing screen or buffer, verifies PRIME
export/import, and makes two atomic TEST_ONLY calls. An XRGB-only result does
not qualify RGBA_8888. An explicit `--present` also switches two color patterns
and waits for the real kernel sync_file status, then restores the original
plane FB and geometry. Only use this on an attended, isolated bench: changing
the plane temporarily obscures its display. Confirm actual red/blue pixels
and alternating patterns separately. This tool does not exercise GPU shaders,
Android services, or protected buffers.

## Local compilation evidence

The exact ACK 6.18.39 source and ARM64 configuration derived from the pinned
Flame config compile with NDK r28c Clang 19: `simpledrm.o`,
`drm_format_helper.o` and the new `drm_format_helper_test.o`. The ARM64
compile caught an invalid post-initializer alignment attribute in the KUnit
case; its declaration now carries the attribute before the initializer.

The staged native panel passed compile and modpost against the V17 export list
and linked into an AArch64 `.ko` after correcting the existing GPL-2.0-only
source's noncanonical `MODULE_LICENSE("GPL V2")` metadata to `GPL v2`. The
original source is hash verified before that one metadata substitution. No
display sequence, GPIO values or regulator behavior changed. It was built
with `modules_prepare` and the pinned `Module.symvers` as extra symbols.

The local environment uses different compiler and tool versions than the
shipping V17 build; local configuration derivation also differs (e.g. Rust
and BTF availability). These files do not qualify as replacements for the
V17 kernel or modules. No driver/module was loaded, no board DT change was
made, and the ARM64 test object was compiled but not executed on the phone.

The same corrected ACK patch was also built into a minimal **x86_64** Linux
6.18.39 guest and run under QEMU 10.0.13 TCG without networking. KTAP reported
`drm_format_helper_test`: 18 named tests and 80 leaf cases passed, zero
failures/skips, including `drm_test_fb_blit_abgr_to_opaque_rgb`.
This is execution of the kernel test logic, not a test of an ARM64 display
controller, a DMA-BUF produced by the A6xx GPU, or PixelOS HOME. The QEMU log
SHA-256 is `8ece9dd9139ced6ff8cb340da054e97209ed07312e0f0b9aeb9bd1fa401ab199`.
