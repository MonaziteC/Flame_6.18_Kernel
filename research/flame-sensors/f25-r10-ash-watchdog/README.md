# Flame R10: current-deadline ASH watchdog candidate

Source-only, derived from an authorized local copy of the exact stock
AArch64 vendor `libash.so`; the stock and modified library are not included.
This candidate corrects a real watchdog queue race; it does **not** assert
that the race was the actual observed device failure, or that SSC transport
and SLPI recovery are fixed. Do not patch the frozen R9 image.

## Root defect and narrow change

The real watchdog API starts a timer for each guarded operation. The sensor
HAL's activate/batch/flush/register/unregister/configure-direct operations use
15-second timeouts. The watchdog selects the earliest timer while holding its
mutex, then releases/reacquires that mutex during condition-variable wait.
The stock decision compared current monotonic time against an earlier saved
deadline. It verified only that the *current* queue was non-empty, then chose
its current earliest operation for logging and SSR. Thus a timer removed
while the watchdog was reacquiring the mutex could cause a different,
not-yet-expired operation to spuriously trigger a real SLPI SSR and process
abort. A newly earlier already-expired deadline should also be evaluated
against the actual queue, not the old one.

Seven instruction words in place at VA 0x4cb0..0x4cc8 fix this. Under the
already-held original watchdog mutex, recheck current size, read current
begin node and its actual deadline, perform signed monotonic comparison, and
return to the original scheduling loop for a future deadline. Rewrite log
address setup using one position-independent ADR to the identical literal.
No code cave, no additional calls, no weakened true timeout, no timeout
extension, no disabled SSR, no fabricated handle. For genuinely expired
current timer, the unchanged path retains the actual operation name and
reason code, original ASH logging, original SSR call, queue clearing,
five-second wait and actual eventual abort. The root transport problem needs
separate investigation/fix.

The candidate has same 33,160 byte size and ELF/symbol/relocation layout as
its original. Diff confinement: 37 changed bytes in the 28-byte code window
and the 16-byte GNU Build-ID descriptor. The deterministic new ID replaces
stock Build-ID solely so later real logs cannot misidentify modified code.
No program header, SONAME, import/export, dynamic, section or relocation
change. Original metadata/xattrs/uid/gid/permissions must be preserved by
any subsequent authorized vendor image integration.

## Exact inputs/outputs

- Stock SHA-256 `0c55f97b37423d6e64b0ce1b35f08df8cd815148016d0ca63395d77b5e6225f6`
- Stock Build-ID `232a401722f4244b12dcb0b2169e16b1`
- Candidate SHA-256 `e734ef4b76fb78fec8bdd4d404f1068019062ec04ef25750fd530cfa3f2c6170`
- Candidate Build-ID `ff3d33d2a84b6cee5ae4cf9ba4222d38`

The patch generator checks exact input SHA, ELF class/machine/type, original
Build-ID, original instruction word sequence, original tag, uniquely backed
RX/R file mappings, candidate SHA and changed byte range. Refuses altered or
already-patched input, existing output, or in-place edits.

```sh
python3 patch_watchdog.py /authorized/input/libash.so /isolated/output/libash-candidate.so
python3 verify_elf.py /authorized/input/libash.so /isolated/output/libash-candidate.so --objdump "$LLVM_OBJDUMP"
python3 -m pip install unicorn==2.1.4   # in a separate test environment
python3 test_watchdog.py /authorized/input/libash.so /isolated/output/libash-candidate.so
```

## Offline verification

LLVM static disassembly verified seven exact replacement words and unchanged
consequential path. `readelf` header, program/section headers, dynamic tags,
symbol tables and relocations are identical, except the explicitly updated
GNU Build-ID note. The Unicorn test executes the actual stock and modified
AArch64 watchdog decision and original consequent path with a modeled queue
under the held mutex. All external log/SSR/clear/sleep/abort calls are
intercepted and checked; no DSP/device is touched. Focused stale deadline,
empty queue, already-expired current timer, and earlier replacement cases,
plus 12,000 deterministic randomized queue snapshots PASS. 7,295 snapshots
contain a genuinely expired current timer; 1,143 modeled stock decisions
would spuriously SSR+abort when current timer isn't expired, and no fixed
case does. These are test coverage counts, **not** field incidence estimates.
For real expirations with the same queue decision the original and candidate
produce identical operation, SSR reason and subsequent clear/wait/abort.

## Runtime distinction

If this candidate boots later, verify its actual SHA/Build-ID before attributing
results to it. A continued watchdog abort now implies that the current
queue's deadline was passed, assuming this candidate is loaded and the actual
watchdog state was coherent; capture the named timed-out operation and true
transport/SLPI/listener/service recovery chronology. No new timer policy,
sensor disabling, fake sensor handles or modifications to Android system or
physical persist are provided here. Runtime restoration should be verified
separately through the same actual sensor identities and fresh events, not
just absence of reboot.
