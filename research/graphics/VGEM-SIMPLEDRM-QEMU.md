# Split DRM integration and isolated scanout test

## What selects each device

This uses pinned Android 17 DRM composer `87daba89b05fabc7f1e9316e3f283f19fd0c45cd`
and minigbm `ce79bbee67b3e2ea7abb110e1415e9ceceaa6471`.

- [Composer ResourceManager](https://android.googlesource.com/platform/external/drm_hwcomposer/+/87daba89b05fabc7f1e9316e3f283f19fd0c45cd/drm/ResourceManager.cpp#55)
  opens the **display's primary card**, not the render node. Its
  [optional override](https://android.googlesource.com/platform/external/drm_hwcomposer/+/87daba89b05fabc7f1e9316e3f283f19fd0c45cd/utils/properties.cpp#159)
  is `vendor.hwc.drm.device`. With no override it scans `/dev/dri/card%`:
  a missing path ends enumeration, but rejection of an existing card does
  not stop it trying the next card. A candidate must satisfy
  [universal planes and ATOMIC](https://android.googlesource.com/platform/external/drm_hwcomposer/+/87daba89b05fabc7f1e9316e3f283f19fd0c45cd/drm/DrmDevice.cpp#77),
  and usable connectors/CRTCs determine display pipeline binding. With
  `msm.separate_gpu_kms=1`, the GPU-only MSM driver has render/GEM features,
  not KMS/ATOMIC. It is not a display card.
- [minigbm](https://android.googlesource.com/platform/external/minigbm/+/ce79bbee67b3e2ea7abb110e1415e9ceceaa6471/cros_gralloc/cros_gralloc_driver.cc#118)
  independently tries renderD nodes before primary cards and picks a usable
  backend. Its MSM backend allocates WC/SCANOUT GEM on its selected DRM node.
  The AOSP Mesa userland must also be built for this actual MSM target; this
  cannot be assumed from the kernel device selection.
- [Composer back end](https://android.googlesource.com/platform/external/drm_hwcomposer/+/87daba89b05fabc7f1e9316e3f283f19fd0c45cd/drm/DrmFbImporter.cpp#65)
  imports the mapper's DMA-BUF FD into the **display** DRM device with PRIME.
  The LINEAR modifier is the zero/NONE value, so the pinned importer uses
  plain ADDFB2 for it. Known nonlinear metadata takes ADDFB2-with-modifiers
  instead. Do not discard a nonlinear modifier or invent valid metadata.
  The simpledrm test profile only qualifies LINEAR and must keep compression
  disabled at allocation. Correct stable-C Mapper metadata/FD layout remains
  a separate test in the actual product.

Do not hardcode card0. Read the selected node's DRM driver/capabilities and
connected connector. The test below really has renderD128 on VGEM and card1
on simpledrm; card0 exists but belongs to VGEM. The new test performs the same
initial connector probe as libdrm-style userspace (zero `count_modes` before
retrieval). Enumeration alone is not a scanout result.

## Actual kernel/scanout result

A dedicated x86 QEMU TCG guest used the exact ACK
`3dd93d5f1d922d5aa97103f2322c46b724c62e17` plus the ABGR patch,
real VGA VESA scanout and real DRM device ioctls. VGEM was a separate memory
producer; no GL, Android service, or physical Qualcomm hardware was involved.

1. The guest allocated two fresh, CPU-filled, unprotected objects using
   VGEM's render node; exported their DMA-BUFs and imported both on simpledrm.
   ABGR8888 LINEAR ADDFB2 followed by atomic TEST_ONLY and initial modeset
   succeeded. The explicit QCOM compressed modifier request was rejected
   at ADDFB2. It was never used in a real commit.
2. VGEM attached an actual unsignaled kernel DMA reservation WRITE fence to
   the second buffer. The DMA-BUF exported it as a sync_file. The second
   atomic commit used that FD in `IN_FENCE_FD` and obtained a real
   `OUT_FENCE_PTR` FD. The out-fence stayed unsignaled for the poll window
   and until just before the test signaled the VGEM producer fence. Both
   sync_files subsequently reported success.
3. QMP exported the actual QEMU display. It stayed RGB `(224,96,48)` while
   the producer fence was pending, and showed RGB `(32,160,221)` after
   completion. Both 1024×768 PPMs were uniform across the entire frame. QEMU exited with status 0 after the guest's normal reboot. Their
   SHA256 digests are:
   - pending `908d88e64561e884bfd161b859d3ed6b4336ffa893d657b79053b5fba2dfcf4e`
   - complete `738b2868fb1312243a79a9b1360a60f91122cd80eabe09704db786a65d401664`

The emulated result covers cross-device attachment/import, ABGR format
support, linear plane validation, explicit acquire ordering, output fence
completion and scanout bytes. It does **not** certify MSM WC cache behavior,
a real GPU-written buffer, real Pixel display firmware, native panel timing,
protected buffers, or PixelOS/SurfaceFlinger boot. The vgem fence is a
real kernel fence driven by the bench, not a report fabricated by the test.

## Reproduce (internal engineering bench only)

Use the patched ACK and a minimal x86_64 serial-console configuration, e.g.
the previous format KUnit build's config with KUnit disabled and
`SYSFB_SIMPLEFB DRM_SIMPLEDRM DRM_VGEM DEVTMPFS BLK_DEV_INITRD RD_GZIP TMPFS`
enabled. Build a separate `bzImage`. Use Debian's QEMU 10.0.13 (TCG) and
SeaBIOS with the standard VGA option ROM. VGA mode `0x344` gives the required
32-bit 1024×768 VESA scanout. The guest program refuses to start except as
PID 1 with the QEMU TCG CPUID signature, and writes only brand-new test buffers.

```bash
cc -std=c11 -O2 -static -Wall -Wextra -Werror kms_vgem_smoke.c -o guest-init
python3 run_kms_vgem_qemu.py \
  --init guest-init --kernel /path/to/arch/x86/boot/bzImage \
  --qemu /usr/bin/qemu-system-x86_64 --qemu-data /usr/share/qemu \
  --seabios /usr/share/seabios/bios-256k.bin \
  --vga-rom /usr/share/seabios/vgabios-stdvga.bin --out NEW_RUN_DIRECTORY
```

The runner uses QMP over subprocess stdio, disables networking and host
passthrough, saves serial evidence and two display dumps locally, and exits
nonzero if the guest markers, output pixels or clean QEMU exit are missing.
This is not a phone test package.

Example successful guest kernel SHA256 `100f0e29e9e457c450698f056f0d334fe7294a85b3090139f6ae65d4a73ed666`;
serial log SHA256 `9cd17967412c42fde5cfc3f8c4bd819df40718d0b1d5a40b29c3706c94105fed`.
