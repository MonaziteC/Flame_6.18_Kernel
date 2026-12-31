# Flame R12 processed Camera2 + encoder capability diagnostic (source only)

Purpose: distinguish proprietary Google Camera's **pre-open viewfinder selection**
from the real Camera2/CAMSS/NV12 physical data path. No APK modification,
framework change, codec disable/reclassification, fake capability, raw
advertisement, persistent property or calibration writes. No automatic test,
root, flash, module load, reboot, app launch or hardware codec creation.

## Evidence and limits

The supplied GCam APK's viewfinder selector filters actual preview sizes by
blacklist/aspect/height and then tests isSizeSupported() on the first
matching MIME hardware **encoder** from MediaCodecList.REGULAR_CODECS.
An empty final list throws before CameraService connects. A decoder-only
candidate cannot satisfy this predicate. A previous actual test reached
CameraService after the codec filter was skipped, then the native GCam
engine rejected an empty static metadata list: distinct issues. Neither
is established by an allocator-only fixture. The real current encoder
list/order/profile levels are still needed. This probe keeps all codecs
unaltered and does not attempt to encode. It records the same public size
predicate and uses a standalone processed Camera2 stream without GCam's
encoder filter. Native hardware encode and native GCam HDR+ eligibility
remain separate actual acceptance work.

## Build

./build-offline.sh OFFICIAL_SDK_DEPS_DIR R8_JAR NEW_OUTPUT_DIR uses public,
immutable Android17-r1 SDK files and known R8 D8 jar, checks every input
SHA, compiles Java with no hidden APIs, runs synthetic host checks, builds
and verifies a disposable locally signed APK (only standard CAMERA permission).
Use the official SDK pins documented for the team's preceding Camera2 raw
probe. Android public current jar is labeled API36 by aapt2; APK min SDK35,
target SDK37. No NDK/native libraries needed. The signing key is local,
private and disposable. Do not publish the key, APK, tool/plugin binaries,
user log output, or OEM/vendor content in a source-only handoff.

Offline verification performed: 25 actual pure-Java arithmetic/matching
fixture cases PASS, actual SDK javac + D8 compile PASS, aapt2+zipalign and
apksigner v3 verify PASS. Synthetic fixture frames are never device evidence.
No simulator/device execution or physical frame PASS is claimed.

## Later one-pass runtime, only on explicitly authorized R12 boot

1. Verify release lock, boot_id, system_server PID, Enforcing, actual R12
   kernel and camera vendor payload at the host. Keep any immediate Venus
   test separate; no camera/codec client may run concurrently with this probe.
   If the later release changes kernel, review the exact EXPECTED_KERNEL constant in
   MainActivity rather than bypassing it. Install the independently reviewed
   test APK only with authorization. It cannot alter GCam or system settings.
2. Close GCam and any other camera/video client. Open Flame YUV Proof manually,
   aim at a textured well-lit non-private object, tap once, grant normal CAMERA
   permission, slowly change the view for approximately five seconds. Stay
   foreground. No images/recordings or pixels are saved. FlameYuvProof
   logcat tag contains only public capability data and sparse aggregate stats.
3. It inspects actual camera ID0 rear, hardware level/capabilities/RAW metadata
   presence, public SurfaceTexture, PRIVATE, YUV, and RAW_SENSOR output lists.
   For exact AVC+HEVC first hardware encoder selection order, prints all
   matching hardware encoder names/index, first one's profileLevels, alignment,
   ranges and isSizeSupported() for the actual public preview sizes. Missing
   or unknown metadata remains explicit. It NEVER calls MediaCodec.create,
   changes ranking/visibility, invents supported dimensions, or claims encode.
4. Open only camera0 and only actual advertised YUV_420_888 1024x768 or
   640x480, otherwise one actual bounded alternative size. TEMPLATE_PREVIEW,
   one ImageReader, no RAW stream, no recording/photo, no display/GLES or
   encoder dependency. Output timestamp base explicitly SENSOR. These
   framework timestamps are not proof of physical exposure SOE.
5. Requires at least 8 actual distinct result+image timestamp pairs,
   increasing and exact-match, span >=500ms, >=4 textured valid frames and
   a real scene change. Every image plane must have correct format, actual
   full crop, validated mapped stride, pixel stride and extent (including
   nonzero buffer positions); deterministic sparse aggregate reads across
   all 3 planes establish nonconstant luminance and response. No pixel
   content or digest is logged. Mismatches/overflow/failed capture/timeout
   yield UNPROVEN, never fake PASS. The app allows one test per activity.
   Real frame evidence may be printed before cleanup; final YUV_PROOF_PASS
   is only printed after camera device close callback and reader close,
   with no late cleanup. A 4-second cleanup timeout reports UNPROVEN; no
   retry/force-reset. Binder calls may block despite the host timeout, so a
   missing close callback never permits another test automatically.
6. Installed R9/R10 internal RAW+NV12 diagnostic can be triggered by this
   real processed configure; collect separately its actual paired samples,
   sequence and timestamps. It stays RAW-capability OFF and cleanly reports
   diagnostic failure/fallback independently. If processed test succeeds,
   this proves a real Android processed camera path independently of GCam;
   it does NOT prove raw, optical calibration, HDR+, physical SOE, applied
   exposure/gain or real video encode. If it fails, use actual camera provider
   and CAMSS traces to locate the physical boundary. Preserve GCam separate
   as the user-visible app acceptance target.
7. Collect tag FlameYuvProof + existing scoped CameraService/HAL/raw internal
   diagnostic logs and host stable boot/process identities. Do not run during
   Venus or repeat hardware load automatically. No broad log uploads or
   raw image captures.

Source whitelist: AndroidManifest.xml, build-offline.sh, README.md,
src/org/flame/yuvprobe/MainActivity.java, src/org/flame/yuvprobe/YuvProof.java,
test/org/flame/yuvprobe/TestYuvProof.java, SOURCE-SHA256SUMS.


R12 exact kernel pin: 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus
Generated with the reviewed source-only retarget procedure. No device operation.
