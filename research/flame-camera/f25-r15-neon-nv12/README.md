# R15 exact-output ARM64 NV12 conversion optimization
Purpose: remove a CPU bottleneck from the real Pixel 4 software ISP for
ordinary processed Camera2 preview/JPEG and keep the existing R13 AGC,
sensor, raw, camera HAL, signed IPA, allocator and codec paths unchanged.
No fabricated camera metadata, HDR+, hardware encoder/decoder capability,
RAW calibration or phase/timing claim. No kernel/system image edits.

## Exact source and relocation
Apply neon-nv12.patch on the same full libcamera v0.5.2+Flame source
closure used by R13. It changes one TU:
src/libcamera/software_isp/flame_bgr_nv12.cpp. The existing two-row
NV12 emission already calls this function. ARM64 NEON converts 16 pixels
from each of two rows in parallel, using the original Y coefficients,
the original 2x2 chroma *channel sums* before division, and identical
rounding/clipping for full and limited BT.601. It neither guesses chroma
order nor converts a different color matrix. Tail pixels and non-ARM
builds retain the exact old scalar loop. Input overflow, length, even
shape, negative/invalid range and alias guards remain unchanged. No
additional DMA fences, memory imports, raw extraction or consumer API.

Build with the release Android NDK r28c/API35 and original reviewed
R13 reconstruction toolchain. See R13's canonical libcamera build
README for its exact dependency pins and preparation. Use source-only
build-neon.py with a prepared original R11 core build, its canonical R13
AGC rebuild directory, authorized old vendor library inputs and the NDK,
Ninja and Meson Python environment. It re-links the existing canonical
R13 exactly, patches and recompiles one Android ARM64 TU, and independently
verifies the replacement. Python Unicorn 2.1.4 is used only to execute the
freestanding synthetic real ARM64 object fixture. No qemu install or device
access needed. The original compiled object is renamed *only* in the
fixture so both real old/new functions execute on the same bytes.
Never distribute private signing keys, original vendor DSOs or a device log.

Actual reconstructed R13 baseline: 745898efb71a28d61a1c55fc154e527bee2d02253f411d5c99c58bbe23e6be44
1,398,352 bytes. Candidate: de845a9ed60b572fb2ed8f9770d915e598d163765f2fceb6bb399e4f91dbd837
1,398,880 bytes. All actual 2720 dynamic symbols (including names, versions,
type/binding/visibility/data/TLS sizes) and five ordered DT_NEEDED preserved,
same original IPA embedded public DER and actual detached signed IPA verified.
RELRO, NOW and NX stack. No RPATH or RUNPATH or private build path. Only
replace /vendor/lib64/libcamera.so in the exact combined vendor image;
preserve inode, file context, mode, permissions and all other paths.

## Offline evidence
Actual NDK output hot vector loop 59 instructions per 32 pixels vs old
steady 82 per 4, about 11x less retired instructions in the conversion stage
only, not a wall-time estimate or camera FPS claim. Emulator exercised actual
old and new objects on 33,554,432 RGB samples across both ranges, 1500
randomized chroma, all varied tails and padding, unaligned buffers, actual
4024-wide row pairs, and nine failure inputs (invalid sizes, spans, alias,
range). Output bytes and padding match. Neither host mocks nor emulator
establish actual phone throughput, optical image quality, physical timing,
or Android framework camera capture.

## Remaining real GCam/video limitations
Existing custom HAL only accepts UNKNOWN/JFIF/V0_JFIF dataspaces; explicit
BT709 remains rejected. The actual source pipeline produces full-range
BT.601 matrix Sycc (sRGB transfer). Simply accepting BT709 is incorrect:
real limited BT709 video output requires correctly transformed matrix/range
and transfer, real Mapper/encoder surface plane validation, and real video
stream/request tests. No captured R14 GCam log shows such a request. Do not
present this source limitation as the verified GCam crash cause. Separate
Codec2 hardware AVC/HEVC encoder enumeration and actual encoded-frame proof
are still required for GCam's encoder filter. Native Venus decoding or local
C2 decoding alone cannot satisfy it. Valid RAW/HDR+ remains gated on real
physical synchronization, calibrated metadata, and actual buffers.

One on-device qualification after normal boot: ordinary processed
Camera2 real distinct frames + normal preview/still image, compare actual
existing Debayer frame processing cadence to previous R13 on same sensor
mode, then actual GCam preview & video with qualified hardware codecs.
No false pass if startup or capture fails.
