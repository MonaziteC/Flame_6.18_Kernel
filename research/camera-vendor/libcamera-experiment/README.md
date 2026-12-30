# Flame camera: vendor-only source integration experiment

**Not a deployable Android camera HAL. Do not flash, install, or start a provider
from this archive.** Contains new source, public ABI headers and verification
metadata only. No original vendor ELF, calibration image, camera data or signing
private key supplied. The working Android system, F15 vendor and boot package
remain unmodified.

## Measured evidence

The initial user's capture showed IMX363 bound, CAMSS registered and Camera2=0.
Then four consecutive genuine 4032x3024 optical frames, FourCC pBAA, bus code
0x3007, stride 5040, 15,240,960 bytes, nonzero/differing hashes, test pattern=0
and cleanup PASS proved the rear-wide physical chain. The log lacked uname and
the user may have swapped kernels; this does not establish an exact RAM image
identity.

Issued F6 vendor base SHA256:
ab5a7da5bccbd081ed6b4e4e60fe4754f576b31999018cfa3a15779f839c67e1.
The F7 recipe only touches ext4 blocks 16744+419 and 32780+2308; F15 only writes
block 176378/init 1478 bytes, block 2373/build.prop 9307 bytes and block 176585+
0xc84/12 bytes. They do not overlap the camera paths below. Expected issued
F15 raw image SHA256:
a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d.
This is proof of the issued image lineage, not confirmation of the currently
installed vendor partition.

| File | F6 ext4 blocks | SHA256 |
|---|---|---|
| provider executable | 2130-2177 | 0749c1a5befd72f24ba76e799a1435559ce948dd8fef73da7c5046d5fa54c0d7 |
| provider rc | 17174 | 17e09328c75ac2221cf94ba170f506c795066fc95323a5c44fec4cf52f80f692 |
| provider VINTF | 19323 | 76be4668c3a75d2ea1774c5785f8bfae76eb11e7e7a31f2c26f1bad8e8df806b |
| camera.msmnile.so | 132160-133655 | 38675ac281cbe51e41594c10979486819a071ce1a6ae2cecfcedeffe57d54bcf |
| libgooglecamerahal.so | 168126-168274 | 8f531846aec9c43c2cec109c2714e1e696e5b86d3eed14a0c7e8eeda9f4a3001 |
| libgooglecamerahwl_impl.so | 168346-168569 | 37c8d7c3ef31defd1d0ed634db6e4e3d62af05c262c7aa3aec188bce8be1f354 |

Although the provider binary is named android.hardware.camera.provider@2.7-service-google,
its real VINTF is AIDL v1 internal/0. Google HWL forwards to Qualcomm
camera.msmnile and its private camera request manager/CSL/ISP ioctl ABI
(CSLHwRequestManager, CSLHwIFEKmdQueryCap, etc.). Upstream qcom-camss exposes
standard V4L2 media graph, not this private Android 4.14 ABI.

## Implemented artifacts and tests

- The public [coral donor](https://github.com/HemangKumawat/omarchy-mobile-coral)
  documents libcamera+SoftISP, not an Android provider. Pinned
  [libcamera v0.5.2](https://github.com/libcamera-org/libcamera/tree/v0.5.2)
  maps pBAA/V4L2_PIX_FMT_SBGGR10P to SBGGR10_CSI2P, defined as 4 pixels/
  5 bytes. Do not hard-code RGGB or ignore h/v flip format changes.
- 0001: genuine IMX363 sensor helper/properties only for that sensor. Actual
  register 0x0204 range 0..480 matches public IMX363 patch proposals:
  https://patchwork.libcamera.org/patch/28201/,
  https://patchwork.libcamera.org/patch/28839/,
  https://patchwork.libcamera.org/patch/28840/.
  Production factory test verifies 0..480 codes and gain 1..16x, inverse
  rounding error <=1, black level 4096 (64 in 10 bits), all five test pattern
  values. Pixel pitch and 2-frame delay constants from public same-sensor
  evidence; Flame-specific delay/tuning still unmeasured.
- 0002: Bionic-specific pthread_gettid_np + sched_setaffinity port, no global
  affinity changes.
- 0003: experimental real SoftISP NV12 candidate. Existing Bayer functions
  produce little-endian RGB888 in B,G,R memory order. Bounded converter
  produces two real Y+CbCr planes from those pixels; reports full-range
  BT.601/sYCC, checks dimensions/strides/plane lengths and allocation arithmetic,
  correctly exports both buffers, keeps existing RGB output order and
  brackets a shared DMA descriptor once. Invalid mapped layouts mark
  FrameError and return request ownership. **Before device use, further
  short-input bytesused and bad input metadata/abort review remains required.**
  Direct gralloc buffer delivery is not qualified. Real packed RAW capture
  is independent of this experimental patch. Native sensor 4032x3024
  SoftISP output avoids the Bayer border; maximum region is 4024x3024,
  smaller requested output is a crop, not implicit full-FOV scaling.
- BGR/NV12 converter host UBSan + AArch64 compile PASS: explicit full/limited
  BT.601, BGR channel order, true per-plane strides, 2x2 chroma, odd-size,
  short/aliased/overflow rejection with no partial writes.
- cros handle layout matcher: exact public Android17 cros/native handle
  headers preserved. Validate two actual NV12/NV21 planes against Mapper
  metadata, width/height, fourcc, offsets, strides, fd extents, alias,
  modifier and protected content. Host UBSan and AArch64 compile passed;
  fixtures do not claim real mapper execution. Platform-only
  flame_mapper5_layout.cpp queries actual GraphicBufferMapper metadata,
  then calls this validator; still needs matching platform link.
- AArch64 Bionic/API35 NDK r28c build of libcamera/simple/SoftISP/IPA
  compiled+linked successfully. No virtual camera pipeline or fake IDs.
  Without target libcrypto, upstream IPA isolation stays enabled (worker);
  do not disable verification/isolation. Build is the real core, not
  an Android Camera3 HAL. Run bash build-core.sh /path/to/ndk/toolchains/llvm/prebuilt/linux-x86_64/bin /new/work/path.

## Exact remaining vendor Camera2 closure (not a flash procedure)

AOSP Android17 r1 external/libcamera commit
3ab4b94ccdb390661317bdece4acbe0990caeb6c contains Soong support only for virtual
HAL / IPU7 base variants, not simple plus SoftISP. Its cros BufferAdapter uses
legacy private GRALLOC_DRM_GET_* APIs. Upstream v0.5.2 generic Android mapper
assumes tightly packed single fd and derives plane offsets/strides from width;
its generic allocator assumes contiguous planes, YUV postprocessor assumes
destination stride from width. None is deployable unmodified on minigbm.

The issued vendor target level is 7; reference Android17 FCM7
lists camera HIDL 2.4–2.7 and AIDL 1; framework still supports legacy HIDL
providers. Exact r1 LegacyCameraProviderImpl_2_4 loads real camera HAL3 via
hw_get_module. Exact r1 HandleImporter already uses GraphicBufferMapper /
importBufferNoValidate / getPlaneLayouts / lockYCbCr rather than old Mapper2–4;
the installed minigbm stable-C Mapper5 is the proper path. Issued vendor
libui symbols getWidth/Height, getPixelFormatFourCC/Modifier, getAllocationSize,
getProtectedContent, getPlaneLayouts, importBufferNoValidate, lock/lockYCbCr
were verified. mapper.minigbm exports AIMapper_loadIMapper and
ANDROID_HAL_MAPPER_VERSION; libminigbm_gralloc exports cros_gralloc_convert_handle.

References:
- https://android.googlesource.com/platform/hardware/interfaces/+/refs/tags/android-17.0.0_r1/compatibility_matrices/compatibility_matrix.7.xml
- https://android.googlesource.com/platform/hardware/interfaces/+/refs/tags/android-17.0.0_r1/camera/provider/2.4/default/LegacyCameraProviderImpl_2_4.cpp
- https://android.googlesource.com/platform/hardware/interfaces/+/refs/tags/android-17.0.0_r1/camera/common/default/HandleImporter.cpp
- https://android.googlesource.com/platform/external/minigbm/+/refs/tags/android-17.0.0_r1/cros_gralloc/cros_gralloc_handle.h

Vendor source build gates:
1. Matching Android17 PixelOS platform build/Soong with real libui/
   GraphicBufferMapper headers, generated graphics-common AIDL PlaneLayout and
   metadata, libgralloctypes, libhardware, libcamera_metadata, libcutils,
   libutils/liblog matching vendor libc++ and the open libcamera Android
   Camera3 module with simple+SoftISP+IPA, libjpeg, libexif, libyuv. Public NDK
   alone lacks the platform headers/ABI and generated stubs. Do not mix
   NDK libc++_shared.so and platform libc++ across C++ APIs or supply fake
   legacy module/mapper functions.
2. Wire validated Mapper5 metadata to CameraDevice's buffer import,
   configured format and exact direct output stream stride. If actual padded
   stride differs, use real internal NV12 buffer and a stride-aware copy under
   acquire/release fences and DMA-BUF lifecycle; do not ignore mismatch.
   Implement JPEG BLOB using real mapper locks and tail length, bounded
   postprocess copy and correct color-space metadata. Refuse unsupported
   protected/compressed buffers; preserve privacy controls.
3. Actual AOSP vendor targets android.hardware.camera.provider@2.4-service_64,
   @2.4-impl, @2.4-legacy, device@1.0-impl and device@3.2/3.3/3.4/3.5-impl,
   all support libraries from exact Android.bp. These provider implementations
   are not present in issued vendor. The existing AIDL Google HWL cannot load a
   HAL3 module simply by renaming a library. An alternate native AIDL route
   requires real ICameraProvider/ICameraDevice/ICameraDeviceSession adaptation.
4. Only after actual device framework compatibility checkvintf, matching
   vendor manifest and real legacy/0 provider, remove conflicting old
   internal/0 provider from a separate new vendor candidate; use
   ro.hardware.camera=<actual module suffix> through standard hw_get_module.
   AOSP FCM7 source is not proof of the phone's exact PixelOS matrix.
5. Use existing hal_camera_default domain and video_device labels on
   /dev/media*, /dev/video*, /dev/v4l-subdev*. Validate isolated IPA worker
   through minimum correct policy, preserve SELinux Enforcing and ordinary
   Android camera permissions. No broad relaxations, no camera start at boot,
   no IR/laser/biometric activation and no Android system changes.

Qualification: physical RAW chain confirmed. Next real CameraManager
enumeration, debayered optical frames with nonzero/changing content and
cleanup, only then actual matched Camera3/HIDL provider build/VINTF and
device test of camera list, preview, JPEG, timestamps, buffers/fences/start/
stop. No synthetic IDs or test-pattern camera service.
