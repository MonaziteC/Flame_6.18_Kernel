# R12 local Codec2 diagnostic candidate (global C2 stays OFF)

## Observed on R11 versus what is proposed

On real R11 Flame, native V4L2/HFI H264 decoded 24/24 original fixture
frames with matching samples, PTS, EOS, and actual firmware END status0.
The separate C2 local test accepted 26 works and started, then reported
C2_CORRUPTED (14), no *validated* returned works, and returned stop/release
0 with a separate actual END. No second SOURCE_CHANGE was recorded. This
is not evidence of an allocator failure, nor C2 decoded pixels. The exact
failed ioctl was not in the original host log. The isolated local test
also terminated with exit134 after printing FAIL. Actual retained HIDL
library disassembly shows the unused process-wide InputBufferManager
singleton creates a joinable std::thread and later destroys it without
join/detach. Remove only the local factory's notification tuning;
production factory/service path remains unchanged. Normal return is
retained; unexpected termination remains fatal and logs its phase.

Native success used four complete original coded AUs before STREAMON.
Old local decoder queued SPS/PPS-only 34B as a separate OUTPUT buffer and
started immediately. Current R11 kernel has no coded-config flag translation
for that separate buffer. This is a strong earliest-path discrepancy, not
proof of the precise observed C2 error. R12 holds one actual CSD work,
validates bounded Annex-B SPS/PPS, inserts it after the first AUD in the
first IDR AU (if no AUD, before the first NAL). For the reviewed fixture,
34B + 850B = **884 bytes exactly identical to the original AU**. Reject
late/duplicate/invalid CSD, overflow, malformed data, missing first VCL,
and failure, rather than reporting a synthetic CSD success. The CSD
callback remains held until the same actual merged frame INPUT/OUTPUT
DQBUF with matching bitstream ID. Then both callbacks are completed once;
all errors/flush release owned callbacks with non-success. Four original
complete AUs are queued before initial STREAMON; EOS with a real shorter
stream allows starting fewer; CSD-only EOS fails. Public general streaming
would need its own multiple CSD/in-band parameter handling and bounded
startup latency, not the experimental local 4-AU policy.

The ordinary picture requests remain 24 exact original AU bytes, real
V4L2 MMAP capture, real C2 graphic allocator with strict mapper and view
bounds, actual sampled Y/U/V + exact PTS and EOS. No software fallback or
code-generated output image. Callback receipt counts, failed/abandoned
works, actual source/IOCTL/frame stages, allocation/fence/copy stage,
stop→listener detach→release→destroy are separately logged. No buffer
payload, private frame, address, handle, or personal device log is
published. Host must independently prove actual second normal firmware
END and post-release HFI READY before claiming local output PASS.

## Target-only gate and link evidence

Exact planned release: `6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus`.
Actual Kbuild release must be confirmed before any device assembly. The
existing root debug `u:r:su:s0`, global Enforcing, CAP_SYS_ADMIN, actual
boot/kernel/physical node/HFI/gate params, public C2 opt-in=N, no encoder,
actual same-boot native proof transcript+host END receipt remain required.
R12 uses `/data/local/tmp/flame-r12-native-c2.proof`, deliberately does not
remove the retained failed R11 receipt. Separate boot-bound local marker
still applies. This is not cryptographic attestation against root.

ELF 992512 bytes, SHA256
`633c8df48e1f252a29c977a8387cba90878456e980176c2d04c76e0bebc35c66`.
Actual pinned Android17 API37 headers, clang21 target AArch64/API35 C++20,
23 real source-compiled objects and original reviewed static archives;
see `TARGET-PINS.json`. PIE, RELRO/NOW/NX, system linker, no RPATH/RUNPATH,
no global registerAsService or InputBufferManager import, no kVerified
production constant. Direct HIDL library dependency removed; no new shared
library beyond previous R11 actual local test. Build ID absent, not injected.
All target source objects/link passed. Actual R12 runtime has **not** run.
No media XML/VINTF/SELinux/permissions/kernel extra edits or global public
MediaCodec registration from this change. No benchmark or phone action.

## Tests / reproduction

- Actual decoder source + explicit mock Android/V4L2 boundaries: 10 new
  CSD cases, full24 byte-exact original coded AU submission with exact
  CSD+24 simulated input completions/real-in-test EOS and output IDs,
  plus 22 R11 regression cases, ASan/UBSan PASS. No hardware claim.
- Actual harness pure fixture split/crop/plane math and independent software
  U/V reference, 24 frames, ASan/UBSan PASS. Target has no software decoder.
- 25 synthetic receipt parser cases ASan/UBSan PASS; independently the actual
  archived R11 transcript parses against R11, rejects replay as R12 (private
  archived data excluded here).
- `compile-portable.sh` accepts the already pinned sparse source/header roots
  used by the prior R11 build, compiles only specified TUs. It cannot fetch
  dependencies, root a device, or install anything. Exact object hash pins
  refer to the actual reviewed build environment; `__FILE__` and paths can
  cause otherwise equivalent builds elsewhere to differ.
- `run-host-portable.sh` requires `FLAME_C2_BASE_ROOT` and the **same** original
  generated fixture `57663a58...` (no copyrighted clip/audio). Generate with
  `harness/gen_fixture.py` using the reviewed ffmpeg/libx264 version. If an
  encoder version yields different bytes, test stops; do not bless a new
  pattern as the actual proof fixture. `gate/test_receipt.cpp` can be compiled
  with C++20/ASan/UBSan, and `harness/test_fixture_helpers.py` tests pure math.

The source-only manifest excludes all binary fixtures, objects, ELF, user
logs, device dumps, target DSOs and private build paths. Patch 0001 applies
to the exact R11 **local-only** decoder source (localProofGate already
substituted); 0002 applies to the prior factory (local opt-in macro only);
0003 adds strict output/copy diagnostics without changing decisions.
The source tree includes actual edited TUs for inspection. Never deploy
this code by substituting a production service or flipping C2 module opt-in.

`build-local-portable.sh PREVIOUS_R11_BUILD NEW_OBJECT_DIR NEW_OUTPUT_DIR`
links exact reviewed objects with the frozen static archives and checks
identical target SHA, size, direct dependencies, no global notifier or
production verification symbol, exact R12 release and receipt path. Optional
`--compile` compiles changed TUs with `compile-portable.sh`, and refuses to
link nonmatching object hashes. The preceding exact R11 source/build closure
and Android17 headers/NDK/static source archive build are required; no binary
dependencies or private input logs are shipped here. Both recipes were used
with the retained exact pinned inputs; the link reproduction must match the
actual final ELF. `host/C2/LocalCodec2.ps1` is a source-only R12 helper for the
outer reviewed joint runner, not a standalone execution entry. It does not
request root, enable C2, load a module, replace vendor, or re-run native.
It validates real returned works/listener cleanup and records staged stderr
diagnostics on failure without adding a synthetic kernel timing gate.
