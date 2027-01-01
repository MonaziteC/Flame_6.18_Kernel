# Flame F25-R15 public Codec2 limited qualification (source checkpoint)

This experimental source is a separately scoped Android vendor HIDL 1.0
`flame_venus` IComponentStore. Stock QTI/default, Dolby, system/framework,
F25 audio and other vendor services must remain unchanged. The checked-in
`PublicEvidenceLock.cpp` has **no evidence lock and is disabled**. Do not
install the candidate service/VINTF/XML into the release baseline solely
from this source. No device logs, user data, private evidence lock, signing
private key, or binaries are included.

## What this tests and what it does not

Previously measured native and private C2 tests passed actual 24-frame AVC
content/PTS/EOS and independent firmware END. The first public qualification
is deliberately exact: constrained-baseline/level3 AVC, 320x192, 8 fps,
single session, no secure/adaptive playback, no default rank promotion.
These are the tested geometry and scheduling envelope, **not** a claim that
ordinary arbitrary AVC, HEVC, VP9, hardware encode, Surface output, camera
HDR+, suspend playback, multiple sessions, or production MediaCodec works.
SPS/PPS and access-unit qualification currently admits only the measured
stream family. A subsequent broader capability/bitstream bounds review and
real range/format testing is required before broad codec advertisement.

The early HIDL service publishes immutable narrow metadata only when built
with a separately approved private evidence lock. It never performs module
loads, writes a property, or edits SELinux. It fails closed on unauthorized
build, missing seccomp files, stale/malformed process token, explicit opt-in
withdrawal, timeout, or real V4L2 capability mismatch. The initial passive
qualification uses existing mediacodec_exec and existing property/AV
permissions, not new CIL. Candidate RC (`vendor/flame-public-c2.rc.source-only`)
only initializes nonpersistent enable=0/decision=pending; host review checks
actual property type and HIDL selection before any hardware dispatch.
The reviewed host gate independently checks exact kernel/module/firmware
pins, fresh live SSC, awake/PM state, Android system_server epoch, real
GREADY/strict DMA exclusive group/HFI profile456 and the single physical
decoder node. The built-in kernel Airbrush/Venus interlock owns physical
admission. Only after this does host set enable=1 and
`ready:video<N>:<service PID>:<service start ticks>`. Same PID+start ticks
are verified by the worker against /proc/self/stat and by host across
the entire test. Failure is terminal to the process; host still preserves
the sole one-shot hardware attempt marker. No host replay on uncertain
hardware state. The guard awaits explicit opt-in inertly; a 90-second
deadline starts only on opt-in. Host still independently detects framework
epoch change and requires a real firmware END.

Historical automatic guard and observer source are saved solely as future
research; their RC `flame-public-c2-auto-guard.NOT_FOR_INSTALL.txt` and
`observe-boot.rc.source-only` are **not** part of this passive package.
Do not activate until actual wake/live SSC/epoch and narrow policy are
separately implemented and proven.

## Reproduce source and offline checks

Use the pinned previous R13 joint decoder source and source-built archives,
real AArch64 Android 35/API37 headers, exact Android clang 21, real existing
vendor HIDL 1.0 link inputs, and the R13 synthetic fixture. The
`prepare_public_sources.py` generates the four actual modified decoder
translation units. `build_public.py` validates compiler/DSO/static archive
pins and compiles 26 actual AArch64 TUs/link hardening. Default lock is
disabled; `--evidence-lock PRIVATE/PublicEvidenceLock.cpp` is for explicitly
reviewed qualification only. `make_evidence_lock.py` validates pinned actual
native/private C2 evidence and module/firmware hashes to generate that
separate private source. Never commit private manifest or lock.

`tests/test_qualification.cpp` exercises actual generated 24 access units,
malformed cases and terminal state races. `tests/test_service_identity.py`
tests the actual service token functions using a real host process.
`tests/audit_seccomp.py` compiles/simulates the exact ARM64 base+extension
with upstream Minijail and target syscall numbers (not host x86).
Neither offline test constitutes a real Android runtime or policy proof.

The independent `public-app/` app uses a normal app UID, actual
MediaCodecList(REGULAR_CODECS) canonical hardware selection, explicit
createByCodecName, split CSD0/CSD1, 24 real Image YUV pixel/PTS checks,
one EOS and stop/release, no software fallback. Host requires a second
independent real firmware END for this app session, plus continued
fresh SSC/awake stability. Its source-based build script uses the pinned
SDK tools and public synthetic fixture; test signing key stays private.
Do not mark global MediaCodec working until this actual app proof passes.
