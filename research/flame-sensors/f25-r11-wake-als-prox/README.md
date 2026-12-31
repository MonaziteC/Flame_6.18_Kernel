# R11 narrower stock SSC reset discovery trial (ALS/proximity)

**Exact local R10 vendor derivative, not yet deployed.** This corrects a real
foreground reset-discovery defect for two specifically identified sensor
classes. It is not a proof of the R10 wake root cause or a complete
foreground deadline repair. Original ASH watchdog 15000ms, true expiry
SSR+abort, stock QMI safety escalation, ordinary camera/codec/audio,
non-target sensor paths, SELinux, system and persist are not changed.

## Exact inputs/outputs

Read-only actual R10 ext4 member /lib64/sensors.ssc.so
SHA256 2983cdbbfb63d83feb6ae17e840c2d1a28013b614cbcccd423c172b6d1192894,
size 656792, BuildID ee54544316b7fd552fad5d9265e40c22.
This is the R10 catalog candidate (not R9 original). Its dedicated RAM catalog
path and all previous reviewed changes are preserved. Actual R10 stock
libssc.so SHA bafc4ec47312ef93bed0462d16941b3de5d67ecf03281b64e5308bc8fd64b1a6
is unchanged. Actual R10 libc++.so SHA b3f9261acf0dc87a012eb19a1d632dab5a78a0991aa3c0ff7af351b28eb38953.

V2 local candidate: sensors.ssc.als-prox-reviewed-v2.so, size 656792,
SHA256 43dbed65fa9b79904b5fe45b934b836f6b765828290eaeb87faa914b810df049,
BuildID 4abeb6edef1d8846c39eef02239b69fb.
Exactly 124 actual changed bytes, only 29 pinned instruction slots + 16B
BuildID. v1 SHA7205bae1... is superseded because its trial count log would
have been inaccurate. Do not use v1 and do not publish any binary.

## Actual design and boundaries

Only original reset branch of ssc_sensor::activate_locked (already inactive,
reset +0x10b true) can reach the new logic. Normal cold/active/no-reset path
unchanged. Exact ambient_light and proximity constructor writes verified
at 0x6a9b4..0x6a9c0 / 0x7d3b0..0x7d3bc: native relocated vtable address
point +0x10 at 0x98430/0x99a18. Their actual vtable activation slots
0x98440/0x99a28 relocate directly to base ssc_sensor::activate, no subclass
calibration/refcount side effect before calling base. The candidate
selects the two exact address points at runtime by ASLR-relative ADR:
mismatch falls through original 60*250ms path. Do not use a hardcoded
Android handle, type-only, mutable property or a generic subclass.
Accelerometer/gyro/magnetometer override base activation and perform
calibration/refcount work before it; this is why their paths are excluded.
No sensor capability or identity removed or fabricated.

At original 0x589f4 redirect to 0x59014..0x59038, compare both vptrs,
set count1 for exact target and 2147483648ns (2.147s) actual condition
variable deadline; w28 is zero-extended A64 W-register write. Others
continue unchanged count60 and250000000ns. Still constructs **one actual**
stock suid_lookup client, uses existing real sync request to SSC service,
same exact configured datatype (not default-only), actual existing callback
and matching both 64-bit halves of actual old SUID at 0x5eb24..0x5eb54.
No new fabricated QMI response, callback or handle. After actual destructor
and existing cleanup, matching callback continues exact stock successful
activation. If no matching callback, scoped branch now sets atomic reset
byte true and uses existing std::__1::__throw_system_error(ETIMEDOUT, existing
discovery text) PLT 0x95920. It does not clear reset and continue config.
No substitution of an OK return. On a later real request, the genuine
reset discovery can be attempted again. Original config semantics after
successful identity discovery, including asynchronous SSC configuration, are
unchanged; matching discovery is not proof remote config was accepted.

New throw call 0x59054 is inside original no-cleanup LSDA call range
[0x58eb4,0x590ac); at that point the stock SUID connection/function has
already been destroyed ([0x58b18,0x58b64]). Original frame/CFA and
LSDA unaffected. Base activate call-site [0x588c8,0x588d0) landing
0x58900 unlocks actual sensor mutex and resumes. Physical activate access
[0x5255c,0x52618) landing 0x52700 catches std::exception, actual catch type
pointer relocation 0x9df50. R10 actual libc++ __throw_system_error
constructs std::__1::system_error at 0xaf01c, calls real __cxa_throw at
0xaf034, RTTI system_error→runtime_error→exception. Original physical catch
returns -1; outer ASH stop 0x523d4 then forwards -1 and original HIDL wrapper
keeps -1 (non-OK, existing permission-denied error mapping, not ideal
semantically but precise real std::system_error text). Original ASH
exception landing [0x52388,0x523cc) also stops guard if exception escapes.
No new FDE/LSDA, ELF segment, relocation/import/export, class layout,
other service or hard timeout change. Defensive BRK only if noreturn
throw unexpectedly returns (never convert it to success).

Space is exactly two old duplicate stderr-only debug print blocks within
existing same function with only the original direct entry each (scan all
A64 B/BL/B.cond/CBZ/TBZ). Those duplicate stderr calls are skipped, but main
Android and ASH logs remain. Successful summary at 0x58bd4..0x58bd8 now
computes actual 1-minus-remaining for target, 60-minus-remaining for other
classes, not inaccurate 60 trials after one. This log is real matched
membership timing, not a statement that a physical sample has arrived.

## Important remaining blocking paths and risk

This trial removes a **provably excessive 60 fresh-client*250ms loop** in
the two actual physical wake-related classes and the proven false reset
clear on failed SUID match. In a healthy advertised service without the
expected SUID, one real synchronous query/2.147s wait becomes a truthful
failed activation instead of up to60 fresh connections and a watchdog.
A late sensor may be unavailable until an actual later enable request;
do not silently replay a failed enable. The other sensor classes keep
the old behavior because making a new exception before their specialized
cleanup is unproven. We do not know the named expired guard in the actual
R10 log, so actual cause could be another class/operation.

No absolute end-to-end binder deadline claimed. Actual libssc SUID
constructor 0x14ee0 calls ssc_connection→ssc_qmi_connection→qmi_connect
0xcbfc, then qmi_wait_for_service 0xce58. When service-accessed flag false,
including a runtime QMI error, retry budget is 8*5s (40s) *inside even one
constructor*. Request_suid 0x15290 passes sync=true; stock actual CCI sync
timeout 2000ms, with kernel xmit before waiting. After actual query
destructor 0x58b18, libssc destructor 0xda44 calls disconnect, mutex
0xdbb8, qmi_client_release0xdbfc, then worker teardown0xda4c. True release
has no proven caller deadline. QRTR close synchronously broadcasts real
DEL_CLIENT to all nodes; new A4 DATA-only bounded path intentionally does
not change this control path. Second actual streaming connection constructor
0x58c8c after successful lookup can likewise wait during a later transport
loss. Never claim A4 DATA + this candidate guarantees <15s. Do not shorten
stock global _service_accessed wait, suppress actual watchdog or CCI
>=11 genuine errors SSR blindly. If the real issue is an unavailable
transport/close, need actual source ABI and asynchronous cancellation/drain
outside sensor object mutex, as in independent source wake contract.

On real no-match failure only this operation returns non-OK while reset
remains true; no sensor disable. It uses existing failure mapping (-1).
No change to successful configuration semantics; an async return alone
does not prove remote ACK or actual samples. Source-level per-request
adapter is still necessary for reliable transport recovery.

## Verification / reproduction

NDK assembler A64 instruction stream from patch.S checked without
relocations; use llvm-objcopy --only-section=.text -O binary.
Generator checks exact original size/SHA/ID, original instruction words,
direct branch entries for both replaced stderr blocks, deterministic
distinct BuildID and changed byte allowlist, exclusive separate output.
It rejects arbitrary inputs and aliases. Source-only files:

  * patch.S
  * patch_reset.py
  * test_reset.py
  * verify_elf.py
  * README.md
  * source.sha256

From this directory with authorized local exact R10 DSO and real vendor
libc++ (never publish either), plus NDK clang/llvm-objcopy/readelf:

    clang --target=aarch64-linux-android21 -c patch.S -o /tmp/ssc-wake.o
    llvm-objcopy -O binary --only-section=.text /tmp/ssc-wake.o /tmp/ssc-wake-words.bin
    python patch_reset.py exact-r10-sensors.ssc.so /tmp/ssc-wake-trial.so --words /tmp/ssc-wake-words.bin
    python test_reset.py exact-r10-sensors.ssc.so /tmp/ssc-wake-trial.so
    python verify_elf.py exact-r10-sensors.ssc.so /tmp/ssc-wake-trial.so --readelf /path/llvm-readelf --libcxx /path/actual-vendor/libc++.so

Executed: 384 real AArch64 Unicorn scoped/other branch lanes across three
ASLR bases, exact vptr / neighboring / random pointer, callback true/false,
actual trial count, real original matcher high/low mismatch and match,
original cleanup fragments (lock release, catch result, ASH stop, HIDL
error map), original CFI/LSDA data. Mock external functions not actual
runtime C++ unwind or QMI. Verified exact unchanged ELF header/segments/
sections/dynamic/export/import/relocation/version and matching actual
libc++ RTTI/throw. Wrong original inputs reject. Distinct ID/SHA confirmed.
Neither test means actual physical sample or successful wake. Independent
review requested; do not modify any R10/R11 image before root approval.
