# Flame / Android 17 RAW_SENSOR transport research (source only)

This is a fail-closed candidate, not a claim that Google Camera or Android RAW
capture works on the phone. The normal HAL retains the existing processed
camera contract. The optional separately compiled diagnostic observes a real
internal RAW16+NV12 request in the existing camera domain, without advertising
RAW capability, writing a photo, changing permissions, or returning a RAW
stream to the Android framework. No firmware or physical persist modification.

## Source series and boundaries

* Upstream libcamera v0.5.2 tar SHA256 `cab2196b55487cfc27a1cbf0f83eb420194d280bb44cc6c88a1311ff154844d1`.
  Use the previously audited Flame 0001..0006 patches and R6
  `0007-flame-two-row-nv12.patch` from the camera research lineage. R7 binary
  behavior is preserved by `0007-hal-r7-sizes-and-video-template.patch`.
* Apply `raw-core.patch` to the **R6** source, then `raw-sensor-properties.patch`.
  Copy the original source-only provider directory from
  `research/camera-vendor/libcamera-experiment/provider` under the independent
  source root so `raw-hal-provider.patch` can be applied for both HAL and the
  bridge. Apply the R7 source-equivalent patch, followed by agent5's
  `raw-metadata.patch` (SHA `95ed77069d39c84bbe1980257198a6bfa33033dc9a6c05655d3491b75453e61f`),
  then `raw-metadata-review2.patch` (SHA
  `34b445cbebd1f906dd18a70cca246fe8bd24e50eb84e54e99dad609af0d5d7ba`).
  Preserve any later independently reviewed raw capability gates (e.g. hot
  pixel map) before enabling RAW, not by bypassing checks. `prepare_core.py`
  and `prepare_hal.py` reproduce the respective overlays. The patch files
  are the authoritative staged source changes; no binary patching.
* Optional `raw-internal-diagnostic.patch` is applied **after review2** to a
  separate source copy. Build with `FLAME_RAW_DIAGNOSTIC=1` on all HAL TUs;
  `build_diag.py` reproduces the isolated compile against the prior exact
  Meson build (base source layout `build/` and `src/libcamera-r9/`). Without the
  macro diagnostic is absent. Do not deploy this as the default production HAL.
* Minigbm immutable commit `ce79bbee67b3e2ea7abb110e1415e9ceceaa6471`, with
  previously audited `flame-scanout.patch` and
  `0002-minigbm-msm-strict-linear.patch`. Apply
  `raw-minigbm-linear-r16.patch` last, to the actual source. Adds only one
  linear DRM R16 camera-write+CPU read/write combination; no render, texture,
  scanout, front-rendering, encoder, decoder, or UBWC eligibility. Same actual
  Mapper stable C metadata R16 one component R, 16-bit increment; HAL checks
  requested RAW16 separately from Y16/R16_UINT.

The exact physical sensor data path is one IMX363 4032x3024 packed RAW10
capture, one sensor sequence, one input DMA buffer and one software ISP worker.
MIPI 5-byte groups reconstruct four right-justified uint16 pixel values,
keeping all ten bits, raw Bayer order and exact active area. RAW16 stride 8064,
frame size 24,385,536 bytes. The existing NV12 4024x3024 processed data path
is unchanged. Concurrent requests can contain one raw and processed stream(s),
with truthful packed-to-unpacked conversion and common sequence/timestamp.
The allocator uses 8064-byte stride and padded 24,772,608-byte total R16
allocation. Validate each authoritative one-plane Mapper5 layout, exact
component, modifier=linear, extent, CPU write usage, unprotected content, and
real acquire/release fences; no direct native-handle memory-layout guesses.

`FlameExposureTimeRangeNs` and `FlameAnalogueGainRange` are read-only bounds
calculated from programmed V4L2 controls. The driver's pixel rate is a model,
not physically calibrated line time. These properties are not a manual control
promise or a measured applied-frame promise. Current CAMSS VFE WM_DONE
`ktime_get_ns()` is EOF/DMA completion, not start of exposure. Request sequence
and V4L2 capture sequence are not interchangeable. The source deliberately
does **not** assert `FlameTimestampIsStartOfExposure` or
`FlameCaptureControlsAreApplied`. RAW capability stays OFF until real physical
SOE, exposure/gain association, authentic same-unit calibration, lens shading,
defect/hot-pixel map, valid raw allocation, paired capture and sustained cadence
are established. No placeholder calibration profile is allowed.

## Build dependencies

NDK r28c/API35, Meson 1.7.2, Ninja and existing upstream libyaml/BoringSSL
headers and actual target libcrypto ABI. Preserve existing signed SoftISP IPA
and original libcamera-base ABI; use original verified public IPA key DER
and detached signature. `build-raw-hal.sh` requires them as local inputs and
verifies before building. New private Meson key is never deployed or published.
Use exact Android17-r1 public camera3 C headers and retained private metadata
DSO via `flame_camera_platform.pc` (agent1 independent metadata build evidence).
`build-raw-mapper5.sh` uses official hardware/interfaces commit
`0162af698935100a590b7359581ac8b1b80693e5`, stable-c + implutils, frozen common
V2 and graphics.common V7 AIDL API, official API37 host aidl and libc++.
The generated AIDL headers are build intermediates, not committed source.

Public media source from Android tag `android-17.0.0_r1`: Gitiles archive
compression hashes changed, but exact *entire Git tree* independently
reconstructed from each archive (file bytes, symlinks and modes), confirming
all content equals the official immutable tree. Use `verify-git-archive.py`
then apply `media-archive-envelope.patch` to previous `build-media-deps.py`.

| dependency | immutable Git commit | Git tree ID | archive SHA256 |
|---|---|---|---|
| libjpeg-turbo | a83d12ab3266dae9a9a0ab8f3c1799459d24ed96 | cd127a8dfbc6308349609f2d80c8a3aeb4c745e5 | 99cec5b194b467f12374d09928b0ccb06450c500edd7c56da244569a86dc9556 |
| libexif | e180c53a25cc0f26e6e0caf4a2708c41b8ec5214 | c3de80f1797b04ab760e8d2d4293df86c7624756 | 0598fa1a5e1918f5fe6faa08c7aacd36004afe5740b72e9ea5c5d50ee7abf4fb |
| libyuv | 49130481509c59cdd486a05595fd809adafedf39 | 26e5cb02f4a9ef4b870ecb704cfdf7a1c1174e57 | 14cbc0bfddfb6daeb04cc9b2c52ba9538b6482790e9bc1d015b89821d1e61d5c |

Use actual official reference Android17 build 17174557
`aosp_cf_arm64_only_phone-userdebug` / `SYSTEM/lib64/liblog.so` (security log
symbol `__android_log_error_write@LIBLOG_M`, not an NDK stub), SHA256
`5a7865d5da799bc4e80c9ed7675df2de3fd9f21a139786360c3f49cb3f0bd005`;
`SYSTEM/lib64/libsync.so` SHA256
`35f7b400dc7adaaa29dc8c21d0ecfa253df16d71befc1c2571feb023b6daa989`.
These are private local link inputs, not part of the source handoff. Media
fully rebuilt from verified official source (67 JPEG, 12 EXIF, 44 YUV TUs).
JPEG archive and EXIF DSO match their original reviewed SHA256 exactly;
new YUV archive source content is verified, not presented as binary-identical.

Minigbm original R8 actual library exposes C++21 platform ABI. To avoid an
ABI regression, C TUs use the previous NDK API35 settings, C++ TUs use the
**real platform LLVM21 compiler** (not patched NDK19 headers). Public official
immutable reference:
`platform/prebuilts/clang/host/linux-x86`, tag `android-16.0.0_r4`,
`clang-r574158/bin/clang-21`, git blob SHA1
`056581a619d6facd0ccba8d7f473470f03bd1d66`, 141106320 bytes, LLVM source
commit `9f872551d3c681d06fd303b36f16ed5c274735eb` (same revision in actual
R8 minigbm ELF .comment). Public C++21 `include/c++/v1.tar.gz` SHA256
`2ae42981455e7d5a8133842568e1d85815c1ec91c9e84b33b87e44cd0a57252d`,
`__config` blob SHA1 `e14632f65b877cef33d56fa111bb259b63ba535e`,
`optional` blob SHA1 `78aa34727c147d5d39044fbd7d3d4480737b457e`.
Do not follow the archived host `__config_site` symlink; extract regular
files and use actual official `clang-r574158/android_libc++/platform/aarch64/include/c++/v1/__config_site` with platform namespace __1.
Resource `lib/clang/21/include.tar.gz` SHA256
`0544d78768044a1a810402d687a1f14b242a3012857ea0adedd966db757cce4a`.
The actual old NDK r30 executable build metadata differs, but genuine LLVM
source revision and exported platform C++ ABI closure match. Use
`build-minigbm-r16.sh` with official sparse includes (see SOURCE-PINS.json),
actual authorized target libraries, and official reference libsync; do not
change Android system or any unrelated graphics library.

## Offline evidence (not device results)

* Actual DebayerCpu host linked test: all 12,192,768 RAW10 pixels recovered,
  paired RAW+NV12 byte-identical to single-stream preview, same frame
  sequence and timestamp, one input recycle/two outputs/one real ISP stats;
  RAW-only also uses real Bayer stats. Short RAW, short input, wrong CFA,
  DMA END failure fail closed. Native changed core TUs compile `-Werror`.
* Source-only full Android17 HAL/core build 132/132 and reviewed metadata
  relink; diagnostic separately all 19 HAL TUs `-Werror` + no-undefined link.
  Original HMI ABI, 100 base-library imports and 36 actual signed IPA imports
  retained; original signed IPA verification uses its original embedded key.
* Actual MSM backend host ASan/UBSan `test-minigbm-r16.sh`: both compression
  disabled and enabled, R16 camera+CPU linear only, stride8064 extent24772608,
  no texture/render/scanout/encoder/decode/front-render/GPU data flags.
* ARM64 final minigbm C++21: all actual old 193 dynamic exports and 111
  dynamic imports exact names/version/type/binding/visibility/object sizes,
  ordered DT_NEEDED unchanged, actual mapper 44/allocator6/gralloc utils3
  minigbm references retain exact symbol closure. Real device allocation and
  Mapper lock/unlock remain to be tested. Candidate paths are separate.

For the explicitly authorized diagnostic HAL variant only: start tracing
`camss_flame/rdi_timing` *before* the ordinary app opens preview. First
configuration only, at most four distinct allocated raw buffers/8 seconds
submission window; no image files, sample positions or frame fingerprint.
For physical paired transport acceptance require `paired=1`,
`samples=12192768`, `invalid10=0`, `lowBits>0`, identical actual raw/preview
capture sequence and timestamp; require multiple distinct frame sequence
values. `paired` alone only means transport conditions. `reqSeq` may differ
from true `rawSeq` or kernel sequence. Align kernel trace.sequence and
vfe_eof_monotonic_ns with exact native rawSeq/eofNs; reject stale/invalid/gap
latches rather than assuming CSi SOF is SOE. A skipped/unsubmitted/failed probe
is unproven. It does not prove Android RAW16 allocator/Mapper or GCam, which
must be separately tested on real hardware before enabling capability.

## Attribution and licensing

The libcamera core and HAL follow upstream libcamera LGPL-2.1-or-later and
its existing license texts. Stable-C bridge follows its existing component
license/Android upstream Apache-2.0 metadata definitions. Minigbm MSM source
and narrow addition inherit upstream Chromium OS minigbm BSD-style license
(retain original LICENSE and notices). Android17 AIDL and platform headers
follow their original Apache-2.0 or per-file licenses; Clang/libc++ use
LLVM Apache-2.0 WITH LLVM-exception. Media code remains original upstream
licensing: libjpeg-turbo IJG/BSD/zlib notices, libyuv BSD, libexif LGPL.
The build keeps libexif as a distinct shared library. Preserve all original
attributions and upstream license files when distributing source. This handoff
contains only patches, scripts, fixtures and provenance. It must never include
user/device logs, private photos, calibration/OTP, proprietary libraries,
actual vendor image, compiled ELFs, generated AIDL, SDK/NDK binaries or
private signing key.
