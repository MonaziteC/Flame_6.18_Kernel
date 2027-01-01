# Flame Venus R16 hardware encoder — source-only qualification checkpoint

**Status: offline-built research, not a flashable/released candidate.** No R16
hardware encoding or ordinary Android app encoding has been tested. Do not load
these modules on the unstable R15 RAM baseline. This work does not change the F25
audio baseline, Android system/framework, camera HAL, existing public R15 AVC
decoder, QTI/Dolby entries, firmware or the shipping vendor image.

## Why this matters to Google Camera

The actual GCam viewfinder selection first chooses the first hardware encoder for
the requested AVC/HEVC MIME, then filters SurfaceTexture sizes through its
VideoCapabilities. Existing QTI capability reports were too small for the real
camera sizes. A functioning decoder alone cannot resolve this encoder predicate.

The first native qualification targets real camera sizes **640×480 (4:3) and
1280×720 (16:9), 30 fps**, AVC Constrained Baseline Level 3.1 and HEVC Main
Level 3.1, CBR target 2 or 4 Mbit/s respectively; HEVC only when the signed
device firmware actually reports that encoder bit. These are candidate tuples,
not advertised public capabilities, performance guarantees or tested recording.

Two fixed-size qualifier components are not a complete GCam solution: its FIRST
encoder must truthfully cover the selected aspect-ratio family. Do not add a
range covering unimplemented combinations, lower/disable/rename QTI entries, or
declare unsupported formats merely to satisfy GCam. After native success,
broaden the driver based on actual firmware bounds and test representative real
viewfinder sizes/aspect ratios. Only then use a reviewed single first hardware
encoder with matching Android capabilities and verify the actual live ordering.
HEVC, HDR10, Surface input, simultaneous sessions, dynamic bitrate/frame-rate,
general drain, video-recording and RAW/HDR+ are separate qualification gates.

## Native implementation

The patch is against the exact R15-prepared 6.18 source. The core still defaults
to decoder-only. A separate read-only `flame_sm8150_encode=1` admission is only
provided for late QTable456 research, intersects the signed SYS_INIT_DONE encoder
mask with the HFI4 AVC/HEVC table, and dynamically creates an encoder child
only if admitted. The new encoder module separately requires immutable
`flame_native_encode=1`, CAP_SYS_ADMIN, actual ready core, and the existing
Airbrush/Venus interlock. No auto-load, no automatic boot-time hardware admission,
no Android process encoder access, no USERPTR/DMABUF import/export, no unsafe
sentinel drain, no hot unload. All three core/dec/enc modules are a **matched set**
because their private structures change. Never mix old/new KOs.

The original Google Coral downstream packetizer/driver provides corroboration:
- [4.14 encoder controls and S_FMT](https://android.googlesource.com/kernel/msm/+/1e3bf30f4bab67a7c486f5b06eb2f82beb42c27d/drivers/media/platform/msm/vidc/msm_venc.c)
- [4.14 HFI command packing](https://android.googlesource.com/kernel/msm/+/1e3bf30f4bab67a7c486f5b06eb2f82beb42c27d/drivers/media/platform/msm/vidc/hfi_packetization.c)
- [4.14 common buffer/reconstruction handling](https://android.googlesource.com/kernel/msm/+/1e3bf30f4bab67a7c486f5b06eb2f82beb42c27d/drivers/media/platform/msm/vidc/msm_vidc_common.c)
- [4.14 layer ID UAPI](https://android.googlesource.com/kernel/msm/+/1e3bf30f4bab67a7c486f5b06eb2f82beb42c27d/include/uapi/media/msm_vidc.h)

Specifically, encoder CAPTURE defaults static, INPUT dynamic; perform actual
output registration, not the generic upstream HFI4 dynamic assumption.
RECON type9 is stock host bookkeeping, not an extra DMA allocation. Stock
encoder resolution/format sequence is OUTPUT, INPUT, NV12; the downstream
packetizer does not emit PLANE_ACTUAL_INFO. Use canonical linear NV12
stride/scanlines and actual firmware reply sizes/counts/alignment. Use layer
0xff for the all-layer target bitrate. HFI4 MAX_BITRATE is not implemented;
do not silently declare it or suppress encoder-side unsupported property errors.

Independent actual DMA bounds, pinned MMAP/storage while firmware owns buffers,
real STOP/RELEASE/UNSET/END or ABORT/PAS quarantine, and a permanent no-retry
marker are all required. Successful native frame rows are not proof of actual
hardware END or of correct output pixels.

## Reproduce offline

With the exact prepared R15 kernel source, kernel output and previously verified
clang/LLVM toolchain environment:

```sh
bash build_native.sh /path/to/r15-kernel-source /path/to/r15-kernel-out /new/output/stage
bash build_probe.sh /path/to/android-ndk/toolchains/llvm/prebuilt/linux-x86_64 /new/output/native_encode_probe
python3 verify_bitstream.py --selftest
```

`build_native.sh` operates on an isolated copy of the Venus sources, pins the
original R15 kernel release/vmlinux symbol table and builds the actual paired
modules. The independent ABI audit checks strong imports, every CRC,
modversions, actual AArch64 and both BTF sections. Offline compilation and ABI
matching were completed; any future genuinely stable R16 kernel must rebuild
and re-audit the matched KOs against **its own exact ABI** before physical use.
The native AArch64 probe and both AVC/HEVC software bitstream-verifier fixtures
were built/tested; verifier software positives/negatives explicitly are not
hardware proof.

For actual C2 source compilation and linking to the exact authorized local
Android vendor libraries, use:

```sh
python3 vendor-source/compile_bridge.py \
  --deps /path/to/verified-c2-deps \
  --baseline-c2-source /path/to/verified-c2-source \
  --ndk-toolchain /path/to/android-ndk/toolchains/llvm/prebuilt/linux-x86_64 \
  --vendorlibs /path/to/exact/vendor/lib64 \
  --systemlog /path/to/exact/liblog.so \
  --out /new/output/encoder-c2
```

The actual bridge, component/factory and separately compiled empty evidence
lock link against the exact Android vendor C2/Mapper libraries. The source
store integration is a distinct explicitly callable adapter. No toolkit, device
image, firmware or copied vendor library is included in this source checkpoint.

## Required next physical tests (not authorized by this checkpoint)

1. Before **any** encoder access, establish a new independently stable kernel
   baseline: actual boot/system_server epoch, Enforcing, correct board and
   hashes, unchanged F25 audio, presently working SSC and four DSP/modem
   remoteprocs, awake PM, no suspend/resume error, real stable boot/restart
   isolation. R15 froze before gate on one boot; this checkpoint does not fix
   that or establish safe sleep. Use the existing real Airbrush/Venus interlock,
   Airbrush evidence first or a separately safe boot. Never run physical
   Airbrush and Venus simultaneously.
2. Parent's reviewed one-shot late Venus admission must confirm actual unique
   GREADY and exclusive strict-DMA/IOMMU, actual signed firmware init profile
   456, same boot and fresh live SSC. Explicitly load the matched core with
   `flame_sm8150_decode=1 flame_sm8150_qtbl=456 flame_sm8150_encode=1`,
   then matched `venus-dec.ko` and `venus-enc.ko flame_native_encode=1` only
   as approved. Read actual `flame_encoder_fw` mask and unique physical
   qcom-venus-encoder V4L2 node. No property writes/reload on this boot.
3. One awake boot, serial encoder sessions: native AVC 640×480,1280×720 if
   firmware mask allows, then HEVC 640×480,1280×720 if allowed. Each 24-frame
   deterministic NV12 fixture plus one mapped zero EOS; exact PTS and Annex B
   headers; actual input/output return and streamoff/REQBUFS(0)/close; exactly
   one real direction-specific kernel END in its own timestamp-anchored live
   kernel window. Any failure or uncertain cleanup stops the whole remaining
   batch for that boot; no retries, unloads, resets or clearing markers.
4. `NativeEncodeQualification.ps1` is a **parent adapter**, not a standalone
   user command. It relies on sealed parent identity/awake/live kernel and SSC
   guards; its same-shell final wake/keyguard/epoch check precedes atomic
   per-boot/per-tuple marker and dispatch. Future parent sensor stage plan must
   independently validate fresh before/after `encoder-avc-640x480`,
   `encoder-avc-1280x720`, `encoder-hevc-640x480`,
   `encoder-hevc-1280x720` nonce responses for the admitted mask, while
   keeping passive observation continuous. It collects kernel window, actual
   stdout and hash-matched bitstream for each. Offline PowerShell parser and
   dispatch fixtures do not activate a phone.
5. Independently verify each actual captured bitstream, decode its 24 frames
   and check actual profile/geometry, expected visible Y/U/V pattern and
   exact native frame/EOS/END evidence:

```sh
python3 verify_bitstream.py --codec avc --size 640x480 \
  --bitstream out.es --native-log native.stdout --kernel-window kernel.window
```

   An offline result alone does not establish source provenance. Compare
   candidate hashes, live SSC and kernel epoch; have the reviewed parent
   generate a native proof lock only after genuine device evidence.

## Codec2 / Android registration boundary

The C2 bridge/factory is implemented but dormant: exact Mapper layout and
C2GraphicBlock backing, bounded CPU copy to linear NV12 MMAP (no Android
DMA-BUF import), actual firmware EBD/FBD, separate C2 CPU-written linear
output block, real Annex B SPS/PPS or VPS/SPS/PPS, matched monotonic PTS,
explicit EOS work completes only after driver clean teardown. Unknown layout,
failed ownership or invalid state stops; no software encoder fallback.
The first qualification only supports explicit EOS input, not general
asynchronous drain; ordinary lifecycle/surface tests are required before
production.

`FlameEncoderEvidence.cpp` deliberately returns no proof entries. Neither
store adapter exposes an encoder until a reviewed exact native proof exists.
The **private qualification** path requires the exact native proof, original
kernel notes/module pins, and root-reviewed current process readiness
(`vendor.flame.venus.encoder.enable`, `decision=ready:videoN:PID:startticks`,
`proof_sha256`) with exact board/kernel/user/slot/boot-completed. It must use a
separately reviewed vendor-only implementation, retain Enforcing and existing
DAC/SELinux, and add narrow immutable mediacodec encoder admission only **after**
native proof. Current kernel is root-only. No static roster/property/policy
changes are supplied/activated here. Any required seccomp addition needs
separate audit against the exact device, not a permissive bypass.

Production `appendApprovedPublicEncoders` additionally requires independently
verified ordinary application receipt and exact named HIDL/MediaCodec discovery,
hardware encoding/bitstream/pixel/PTS/EOS and cleanup. Do not merely copy this
library into vendor or enable a trait based on compiler success. A fixed
tuple qualifier must remain low priority; actual GCam first-encoder ordering
must be verified later against a truthful broadened capability set.

Because ordinary Android MediaCodec discovery caches the boot-time immutable
roster, **initial native qualification and ordinary app proof cannot truthfully
be claimed in the same first boot** with today's empty native lock. Collect all
native tuples in one safe boot; save/verify native evidence and generate the
reviewed qualifier configuration before the next boot. Then use that next
boot for a single ordinary app hardware encode run plus camera and regression
checks. Do not rerun already validated native tuples solely because service
registration was added, provided the exact relevant kernel/modules/firmware
and capability evidence are unchanged. No unmeasured capability may be
advertised in anticipation of a successful physical test.
