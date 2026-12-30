# Flame IMX363 Camera3 experiment (vendor-only)

This is an experimental **rear wide RGB** Android Camera3 backend, not a complete
Pixel camera replacement and not an already proven Camera2 app release. The
separate device optical RAW10 test delivered four distinct ordinary 4032×3024
RAW images, packed pBAA, stride 5040, with successful cleanup. The new vendor
HAL passed native build, offline regressions, and package ABI/signature checks,
but has not been installed or executed on the phone.

## Build and provenance

* Libcamera v0.5.2 upstream release, then exact previously archived patches
  0001 (IMX363 properties/gain), 0002 (Bionic affinity), 0003 (SoftISP NV12),
  0004 (frame/DMA integrity), followed by 0005 in this directory.
* Android NDK r28c, aarch64-linux-android35 clang, Meson 1.7.2, pinned host
  generator dependencies as used by the prior build-core instructions.
* Exact public Android17 android-17.0.0_r1 platform Camera3 C headers and
  camera metadata implementation. Provider and HAL use the same private
  source-built libflame_camera_metadata.so, not a replaced system library.
* Real libjpeg-turbo 2.1.5.1, libyuv 1916 and libexif 0.6.21 from Android17
  tagged source (archives/digests in media-build.json). build-media-deps.py
  compiles these with NDK and public platform log headers/ABI. JPEG/libyuv
  static; LGPL libexif separate. Fetch archives from Android Gitiles
  external/libjpeg-turbo, external/libyuv and external/libexif at
  refs/tags/android-17.0.0_r1; extract to corresponding directories and
  verify SHA256 before use.
* Mapper5 uses the concurrently reviewed stable C bridge and official
  Android17 AIMapper/StandardMetadata headers. The retained vendor minigbm
  mapper resolves camera-write+CPU-write usage to linear NV12; imported
  buffer metadata and synchronization are checked at runtime. No private
  native-handle layout guesses.
* Use real authorized retained target libcrypto.so and compatible public
  BoringSSL headers for upstream IPA signature verification. Never use a
  stub or disable signature checks. The build generates a local signing
  key, embeds its public key in libcamera, and signs installed IPA ELF
  after Meson removes RUNPATH. Never publish the private key. Existing
  vendor libc++_shared.so has all required imports; do not replace it.
* Cross pkg-config must expose yaml-0.1, libjpeg, libyuv, libexif,
  flame_camera_platform (official Camera3 C headers/private metadata),
  flame_mapper5 (private bridge), and libcrypto (real target ABI).
  Configure --prefix=/vendor --libdir=lib64 and
  -Dandroid=enabled -Dandroid_platform=flame -Dpipelines=simple -Dipas=simple
  -Dudev=disabled -Dcam=disabled -Ddocumentation=disabled -Dgstreamer=disabled
  -Dlc-compliance=disabled -Dpycamera=disabled -Dqcam=disabled
  -Dtest=false -Dtracing=disabled -Dv4l2=disabled; build with Ninja;
  Meson install into an isolated DESTDIR. Select files in
  camera-overlay-final.sha256; installed libcamera-hal.so is placed at the
  existing vendor camera.msmnile.so variant path in an independent copy
  only. Do not deploy the isolated IPA worker: the retained camera SELinux
  domain does not permit it, and the legitimate signed module is loaded
  within the existing domain.
* No target proprietary library, private key, system modification, vendor
  source image, actual camera frame, sensor calibration, or IR/flash
  experiment belongs in public source history.

## Backend and failure handling

The sysfs enumerator is replaced only for the Flame flavor with bounded scans
of /dev/media[0..63], /dev/video[0..255], /dev/v4l-subdev[0..255]. Character
device numbers match the media interface major/minor exactly; aliases,
non-characters and symlinks fail. Reopens use O_NOFOLLOW and fstat verification.
No generic sysfs grant is needed. Exact qcom-camss platform/media identity
and real graph confirm the rear IMX363 at address 0x10, immutable PHY3
and VFE0 connections, exact CSID0/RDI0 route, and rear/90° V4L2 orientation.
Only this physical RAW10 mode is exposed. Foreign mutable links or live
topology changes cause refusal, not graph takeover. The backend tracks
its two mutable links and releases them in reverse order. STREAMOFF
failure closes the sole capture FD synchronously before releasing queued
DMA objects and latches a per-session fault.

The pipeline exports one NV12 SoftISP output, scales to validated Android
YUV surfaces using real Mapper5 plane strides/lengths and chroma order,
or emits bounded real 4:2:0 JPEG with EXIF and correct footer.
Sensor timing comes from current V4L2 pixel rate and blanking controls;
AE/AWB state comes from actual stable algorithm values. No fabricated
RAW, tele, autofocus, OIS, flash, IR, face-auth, or high-speed capability
is advertised. Nominal optical data: published f/1.7 and 77° FOV;
approximately 4.44 mm inferred from nominal FOV and sensor size (not
calibrated per-unit focal length). Absolute ISO calibration,
application compatibility, sustained FPS and image quality remain unverified.

The separately reviewed IMX363 sticky-power-fault and CAMSS stream unwind
kernel patches must accompany this experimental vendor before release.
Do not weaken SELinux, force-enable failed regulators, rewrite firmware,
or modify Android system partitions.

## Verification performed

* Full ARM64 cross-build passed: Android17 Camera3 ABI, libcamera,
  signed SoftISP IPA and worker (worker not deployed). Reviewed lifetime
  and route safety incremental compiles passed.
* Host real libjpeg/libyuv tests passed: NV12/NV21 stride handling,
  padded buffers and canaries, out-of-bounds, JPEG encode/decode, and
  out-of-space returns without reallocation/abort.
* Actual SoftISP math tests cover 256 empty and 256 full 64-bin
  histograms, dark-frame subtraction, neutral AWB, gain convergence.
* Enumeration helper host fixture tested 576 bounded numeric paths,
  char-only/symlink/regular rejection, ambiguous dev_t rejection,
  out-of-range/wrong-major rejection, strict sensor names; same source
  cross-compiled for ARM64. These are offline gates, not device execution.
* Final nine-file manifest verified, no host RUNPATH/RPATH, globally
  exported HMI (module 2.4/device 3.3), private metadata dependency,
  real retained libcrypto and existing NDK STL symbol closure.
  Exact installed IPA signature verifies with embedded public key;
  one-byte changed host fixture does not.
* Provider service/VINTF/init and vendor-only packaging are separate
  reviewed changes; defer app-level claims until physical test.

Device test: boot proven RAM workflow with independent candidate vendor
after review; ensure SELinux Enforcing and four remoteprocs running.
Inspect dumpsys media.camera for one actual rear ID; open ordinary RGB
preview, capture a JPEG, verify decode/EXIF and close/reopen. Inspect provider
logs for signed IPA, mapper/stream errors, and kernel sensor/CAMSS errors.
Do not log or transmit actual photos by default.
