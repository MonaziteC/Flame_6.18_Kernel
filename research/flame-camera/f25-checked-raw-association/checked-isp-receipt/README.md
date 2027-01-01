# Flame checked SoftISP frame/LUT association (source-only research)

This follows the R15 production candidate and the R13 physical-sequence
scheduled-control source. The R15 camera ELF, signed IPA and NEON output are
unchanged. No RAW capability, fabricated sensor data or temporary hardware
codec removal is included; no device test or release package is implied.

## Actual bug addressed

In the pinned SoftISP, computeParams(frame) is asynchronous; the worker
immediately receives debayerParams_ from whichever prior untagged
setIspParams() callback happened to arrive. AWB metadata can therefore
describe another LUT. A single shared statistics buffer can similarly be
overwritten before the corresponding asynchronous IPA stats consumption.
The existing optional R13 physical-sequence association only proves
scheduled controls, not physical exposure latching. Its source is retained.

The checked path now:

* Adds paired version-1 typed Mojo interfaces for an immutable LUT snapshot
  and matching stats return, keyed by nonzero stream epoch plus request
  sequence. No shared current-parameter pointer or previous-LUT fallback.
  Actual algorithm-space R/G/B gains and 8-bit processing black are recorded
  by the LUT algorithm that produced the snapshot; CCM tables are rebuilt
  from current gains even if legacy caching would skip the rebuild. RGB
  (3x256 bytes), CCM (3x256x3 int16) and gamma (256 bytes) are serialized
  with exact type and length validation, finite gains and a final validity
  flag. Context lookup never creates a missing frame.
* Bounds the retained capture queue at four. Runs one active checked worker
  until its actual output/input-completion signals and matching stats result
  have arrived; prevents shared stats-buffer overwrite and refuses a stale
  epoch, malformed LUT, wrong request, duplicate event, deadline, missing
  controls, failed conversion, mismatched WB metadata or invalid feedback.
  Both paired outputs are error-completed together on failure. On timeout,
  the worker retains buffer ownership until its real input-completion event;
  it is never raced by premature buffer reuse. Stop drains worker/IPA before
  canceling remaining buffers. This mode intentionally prioritizes truthful
  association over throughput.
* Requires the existing verified IMX363 physical-sequence **scheduled**
  control ledger, never the old request-index fallback. The IPA does not
  confuse estimated exposure/gain, optical SOE, processing black or a next
  white-balance state with measured RAW calibration. Capture timestamps are
  retained on actual buffers but withheld from the new strict request SOE
  metadata. Frame-specific algorithm-space gains and a used CCM matrix are
  reported only when matched. The new route is compile-time opt-in
  (FLAME_CHECKED_RAW_ISP) and only a hidden RAW-configured session uses it.
  Device RAW advertisement remains off independently in camera HAL.

The preview-only default uses the existing compute/worker algorithm and
statistics schedule; the v1 module/interface change is deliberately paired
so a new core cannot inadvertently load an old v0 signed IPA. Do **not**
replace only libcamera.so or reuse the old IPA signature for the new
module. No signing key was accessed; deployment would need the matching
core, v1 IPA, required proxy worker and normal verified signing/proxy policy.

## Source ordering and reproduction

1. Use immutable libcamera v0.5.2 (commit
   aa0a91c48ddb38c302390d5c4899cb9e093ddd24), original Flame
   0001..0007 + R9 raw-core/raw-sensor-properties and the exact
   f25-r12-physical-agc/0001-flame-physical-agc-association.patch.
   The simple.cpp base hash is the actual R13 canonical source. Verify
   every BASE-SHA256SUMS entry (ABSENT denotes the new header).
2. Apply 0002-flame-checked-ipa-isp-frame-receipts.patch via patch -p1
   in an independent checkout. Verify CANDIDATE-SOURCE-SHA256SUMS.
   This patch was actually applied to a clean 14-file pinned base and all
   resulting hashes matched the compiled source.
3. Regenerate soft.mojom-module, soft_ipa_interface.h,
   soft_ipa_serializer.h, soft_ipa_proxy.h, soft_ipa_proxy.cpp and
   soft_ipa_proxy_worker.cpp using the existing Meson libcamera Mojo
   generators and Python dependencies. The source schema, not generated code
   copied from an unrelated version, is authoritative. Actual generated
   file hashes are recorded for audit.
4. Build the coordinated core, IPA and worker in the existing NDK r28c
   API35/ARM64 configuration, default off. For an isolated checked research
   build add -DFLAME_CHECKED_RAW_ISP=1; this does not turn on public RAW
   by itself. Existing immutable release package remains the rollback.

Actual Android API35 ARM64 -O3 -Werror object compilation succeeded for
both generated proxy TUs, canonical physical-ledger SimplePipeline,
SoftwareIsp, IPASoftSimple, IPA context, and all five Simple IPA algorithm
TUs. A second SoftwareIsp object built without the opt-in define. This is
an object-compile proof, **not a paired final signed production ELF,
device or camera verdict**. No binaries are included here. The existing
R15 pixel-exact NEON production build was not touched.

## Offline verification

* test-receipt.cpp includes the real generated interface and candidate
  typed encode/decode helpers. ASan/UBSan: 4,096 complete random RGB/CCM
  snapshots, exact integer bytes across all coefficients, and 61,440
  malformed/epoch/shape/gain rejection cases. Failed decode preserves
  caller output. LeakSanitizer cannot run under this host sandbox;
  ASan+UBSan ran with ASAN_OPTIONS=detect_leaks=0.
* test-gate.py CANDIDATE_SOURCE BASE_SOURCE GENERATED_BUILD
  ORIGINAL_ANDROID_BUILD OUT extracts the actual gate declarations and
  state-machine bodies, uses a mocked IPA/worker/ControlList boundary
  (no hardware), and compiles ASan/UBSan. All 16 scenarios passed, including
  both stats/input-completion orders, invalid and stale receipt, wrong
  frame, invalid/duplicate stats, mismatched gains, missing controls,
  deadline before and during worker, buffer ownership, and stop.

## Remaining real work before GCam/HDR+

The sibling 0001-flame-imx363-program-receipts.patch (kernel) provides
opt-in actual powered CCI programming start/end time and result tracepoints
for exposure, analogue/digital gain and streaming epoch. It does not prove
physical SOE or sensor register latch delay. It has a separately compiled
real ARM64 kernel object. Next use physical measured SOE/control-latch
association and authentic same-unit CFA/black/noise/colour/lens-shading
calibration. f25-raw-lsc/handoff/raw-lsc-worker.patch already has actual
private Bayer scratch correction and RAW16 untouched; supply its
FrameParams from the same-frame immutable receipt plus measured mesh, then
verify the real worker receipt before metadata and advertisement. Current
strict LUT sequence implements the missing frame identity handoff but does
not yet activate lens shading or advertise any success property. RAW16
allocator, paired stream cadence and true optical metadata remain needed.

Separately, Google Camera's actual current exception is in viewfinder
candidate filtering by the first selected hardware AVC/HEVC encoder's
VideoCapabilities.isSizeSupported. Only a genuinely working hardware
encoder and truthful capabilities can fix that predicate. A decoder-only
registration or fake caps cannot; the encoder project is coordinated
separately. Airbrush/Neural Core acceleration remains independent of this
software ISP work.
