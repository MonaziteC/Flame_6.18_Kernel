# R12 joint diagnostic host source template

PowerShell 5.1, no Python/WSL required on the user's PC. Root final assembly
must replace the two literal Common/candidate SHA placeholders in
`Test-R12-Venus.ps1` exactly once after actual R12 Kbuild/vendor/module and
optional processed Camera2 artifacts are locked. An unfinalized script stops
before ADB. The existing R11 native child/fixture are unchanged, because
real R11 native 24/24 H264 + actual END already proved that path. R12 local
C2 helper and actual binary pins are separately reviewed. No global C2
registration or opt-in, no auto install, root/unroot, freeze injection,
settings, wake lock, driver reset/reload, or partition operation here.

## Two deliberate manual sleep/wake cycles before ANY Venus module

Use same current R12 boot and existing authorized ADB root. The user follows
one screen-off instruction and one ordinary wake/unlock instruction per
cycle; wait about 25 seconds off. No forced unlock or power setting changes.
Before manual off, sensor guard makes a fresh real full identity/table poll
and acknowledges a unique stage PAUSED nonce. During PAUSED **no active
sensor ADB polling**; independent already-started kernel/HAL/logcat live
monitors remain active, bounded 180s pause, and the host checks liveness and
fatal alerts. Observer/USB can still disturb actual suspend; no fake pass.
After actual framework Awake and ordinary unlock prompt (if keyguard reports
inputRestricted, wait; absent field means only unlock state unknown), the
matching resume nonce runs a fresh full real sensor identity/table check.
Only that poll accepts the respective `after-sleep-1/2` stage. PAUSED is not
READY, cannot authorize a hardware operation, and regular stage requests
cannot bypass these two postwake stages. Actual active 420s observer window
excludes these passive pause periods; at least 40 real polls and 12 real full
static table checks remain mandatory, plus final current full check and
collector drain. Host-side tables retain no private recent sensor event logs.

Each independently marked cycle requires real `mWakefulness` off/dozing and
Awake, exact current `/sys/power/mem_sleep` [s2idle], `/sys/power/pm_test`
[none], paired new same-printk-domain `PM: suspend entry (s2idle)`/exit,
**at least one actual successful PM counter increment** from
`/sys/power/suspend_stats/success`, and unchanged physical SLPI crash_count0.
An aborted freezer entry/exit is not success: exact ACK
`kernel/power/suspend.c:660–668` updates success only if enter_state returns0,
while entry/exit printed on either outcome. Raw PM step counters and actual
SEE clear/set error logs detect device/driver PM failure even if aggregate
success increments. Non-freezer stage failures, identity/table/RP/SLPI/HAL
changes, serious kernel alerts, or incomplete evidence stop before Venus.
One leading exit across a pre-cycle anchor is never counted as a new
transaction, and its potentially attributable success is subtracted from the
per-cycle success delta. Multiple leading exits mean incomplete evidence. No time or physical deep-sleep residency claim inferred from
printk timestamps. AOSP primary source: `PowerManagerService.dumpInternal`
in frameworks/base services/core/java/com/android/server/power and
`KeyguardServiceDelegate.dump` called by PhoneWindowManager policy dump.
The optional state cache is not a biometric authentication claim.

If two observed manual cycles give no actual PM success but all same-boot
sensor/process/RP checks and no genuine error remain healthy, sleep is
`SLEEP_UNPROVEN` (observer/USB wake possible, not proven cause). Only an
explicit user-approved `-AllowSleepUnproven` permits proceeding awake with
native/C2 in that scope; without it STOP before any module. R12 physical
sleepstate PREPARE/POST/SEE bit0 and FastRPC next2 freezer-safe notes are
informational diagnostics only, not an invented DSP ACK or sleep success.

After the sleep stage, user keeps screen awake/unlocked for Venus. Actual
power state rechecked before load/decode/local C2. Exact previous R11
one-shot gate, real HFI masked CTRL status, one core/decoder, native actual
24 frames+END, then one local C2 real 24+EOS+second END (global OFF). Optional
processed camera after local C2, no GCam/RAW/SOE or production C2 claim.
Motion then final active sensor observation, with separate sleep/native/C2/
processed camera status fields. No module reload/unbind/reboot. Failure PC
logs retained; only a changed actual physical boot permits pstore copy.

Static grammar checked all PS scripts. `Test-GuardProtocol.ps1` and
`Test-SuspendProof.ps1` are source-based Windows-host-only mocked protocol/
parser tests, not automatically run and no device calls. The portable
`test_sleep_model.py` checks the matching source invariants and negative
cases offline (not a required user dependency, not actual Windows runtime).
No real R12 sleep, native, C2, or camera claim until actual qualification.
