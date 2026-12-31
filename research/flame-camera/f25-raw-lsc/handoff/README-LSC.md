# Flame real RAW / processed lens shading contract (future R9+)

This source-only candidate does not modify the frozen R9 diagnostic image or
its default path. The RAW capability remains disabled by the existing empty
`kProfile{}`, unavailable physical SOE/applied sensor controls, and the new
unavailable real ISP lens shading proof. No actual user calibration values,
images, logs, APKs or vendor binaries are included.

## Source ordering

1. Actual R9 libcamera source after R7, RAW core and HAL, sensor properties,
   metadata base + review2 + review3. Apply `raw-lsc-worker.patch` to the
   libcamera tree. It adds the real portable correction and opt-in
   `DebayerCpu::processCalibrated` / `processWithRawCalibrated` entry points.
2. Apply `raw-metadata-review4-lsc-proof.patch` **after review3**. It adds
   a fail-closed actual same-frame map / processed-path proof, and restricts
   the current calibration schema to the observed device RGGB phase.
3. Neither patch routes normal requests to the new calibrated worker, nor
   defines any of the success properties/controls. Physical calibration and
   future orchestration below remain required. Do not enable based on a host
   fixture, an identity mesh, a stock nominal mesh, or copied data from another
   device. Do not replace the current diagnostic provider to test this stage.

## Actual correction

- Full active 4032x3024 CSI2 packed RAW10 input, physical CFA phase passed by
  validated config. The RAW16 output is unpacked from untouched captured bytes.
- Before demosaic for processed output, apply an authenticated mesh to a
  private packed Bayer scratch. For each true CFA sample, subtract measured
  black offset, multiply signed residual by a bilinearly interpolated gain,
  restore black, round and clamp to 0..1023. This preserves sub-black noise
  until physical saturation, not an arbitrary floor at black. The mesh has
  Android's full active grid coordinates and R/G-even/G-odd/B channel identity.
- Q16 gain nodes, Q24 spatial weights, no per-pixel division or floating
  calculation. Exact quantized nodes (not a separately estimated HAL map) are
  returned as floats. Raw-only uses the same private corrected pixels for
  actual stats; never applies correction to RAW output or claims a processed
  image exists. Only if all geometry, layout, request/capture sequence, CFA,
  memory bounds, CPU conversion and DMA completion checks succeed does the
  worker return a mesh receipt (`lscApplied`, requestFrame/captureSequence,
  processed flag, CFA, black, mesh size and exact nodes). No receipt on error.
- Existing shared `DebayerParams` IPA ABI remains unchanged. Default queue
  methods still execute the old path, with no scratch allocation, no mesh
  work, no proof flags. The new methods are explicit candidate entry points.

## Required future orchestration (not yet wired)

`FrameParams` must be built from the **same unit's measured** shading surfaces,
black levels, matching CFA and the *actual ISP parameter snapshot used by that
worker*. Do not infer its WB from a later IPA statistics result. Existing
`computeParams(frame)` is asynchronous, and shared `DebayerParams` may still
hold earlier parameters when invoked. For calibrated mode use either a new
explicit synchronous compute method for a frame that returns the actual applied
WB/black alongside the LUT snapshot, or a by-value per-frame IPA parameter
receipt with identity and complete snapshot. New IPA interface changes require
paired real libcamera + IPA builds and signatures. Do not set the gate from
request intent, last available parameters, or `Request::sequence` alone.

Hold the request until the real captured buffer sequence is known and the
matching parameter snapshot is available. Pass an immutable `FrameParams` into
`processCalibrated` or `processWithRawCalibrated`. Store the worker receipt
against that same live request and verified V4L2 capture sequence, before
completing metadata. For processed requests require actual processed output
success; RAW-only receipt must report `processed=false`. Avoid emitting a
receipt from the IPA model side before correction actually ran. Report only
by-value exact `Applied.mesh` and actual applied WB.

Future internal typed controls (not vendor tags):

- `FlameLensShadingMapIsApplied` static boolean property: absent/false until
  physically verified non-RAW path applies the actual same measured map and
  RAW remains uncorrected, with verified timing/throughput and correct CFA.
- `FlameIspParametersAreApplied` per-frame boolean metadata: set only after
  actual frame-specific LUT/AWB and matching worker receipt, not merely
  camera-sensor exposure/gain applied metadata.
- `FlameAppliedLensShadingMap` per-frame float array: actual quantized Q16 mesh
  returned from worker, Android channel order. HAL checks its dimensions and
  same-frame calibrated interpolation and publishes this exact array only when
  requested. It validates the map on every RAW-ready frame, even when map
  output mode is OFF. The verified sensor exposure/SOE/OTP and measured
  black/hot-pixel/RAW16 gates from reviews 1-3 remain independently necessary.

## Offline evidence

Portable `tests/lsc_fixture.cpp`: C++17 `-O2 -fsanitize=address,undefined`,
including four CFA orders, synthetic 2x2, 17x13, 64x64 mesh geometry, full
4032x3024 real geometry (12,192,768 samples). Source unmodified, output padding
untouched, invalid aliases/bounds/mesh rejected; all results differ by at most
one 10-bit code from independent double-precision oracle. Exact applied mesh
receipt unavailable before successful correction and after failed correction.
LeakSanitizer unavailable in the host sandbox; ASan and UBSan enabled.
The optimized one-multiply lerp and bounded 32-bit pixel correction are
bit-identical to the original 64-bit arithmetic over 2,101,248 sample cases
and 200,000 interpolation cases. Host release wall times were variable under
concurrent builds: alternating baseline 61/69/99 ms and optimized 78/61/120 ms;
no stable speed gain or phone FPS claim. Actual handset cadence remains an
opening requirement for production. The default path does none of that
full-frame work, and private internal wrapper calls pass the existing LUT
parameters by const reference rather than adding a per-frame LUT copy.

`tests/debayer_lsc_fixture.cpp`: actual libcamera DebayerCpu, mapped host
memory, raw unpack, NV12 conversion and stats (only DMA-BUF sync ioctl is
explicitly mocked, as real DMA-BUF isn't available on the host). For both BGGR
and actual target RGGB, tested paired RAW+NV12, RAW-only and preview-only:
- RAW16 every sample matches untouched packed source; original source identical.
- Processed NV12 byte-identical to separately corrected packed input through
  the original unmodified debayer path; differs from uncorrected input.
- Corrected statistics sums/histogram identical across all three routes.
- Matched request/capture sequence and exact mesh receipt; no proof for wrong
  sequence, CFA, disabled snapshot, wrong request, or failed DMA END.

Android target: real R9 Meson compile command, ARM64 `-O3 -Werror`, actual new
DebayerCpu TU passed. HAL review4 `camera_capabilities.cpp` and
`camera_device.cpp` independently ARM64 `-Werror` passed. Portable fixture
also compiled ARM64. No complete new calibrated production IPA, vendor image,
physical camera ISP output, or external capability advertisement is claimed.
