# R16 late-only Airbrush host qualification (offline source; no user test release)

This helper matches only the actual linked R16 release
6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint, ELF notes digest
0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645,
and reviewed candidate DT SHA256
ef56e114ae313d8e79b3f65ab363355582aff97ef7f336fb4b8d2a6c72cecb2e.
Exact generated reference DT is required locally as
r16-airbrush-reference.dtb (private candidate artifact; reproduce
via the pinned R16 late-template source tool).

The I2C client must be **absent** at boot. The exact marked SE18's actual
platform controller driver and adapter FIFO capability are verified using
its real native parent and OF node, not the misleading adapter device
link. Native late identity attributes live at
/sys/kernel/flame_abc_cold/{preflight,pin_state,identify,result}.
Read-only status and all-pad plan never create client, claim GPIO, activate
PON or send I2C traffic. The host interprets
"preflight 0 stage=cold-preparation-admissible" as a safe preparation
plan, never a proven electrical or chip-identification result.

The host's physical path is for the matched, separately reviewed awake
orchestrator only: explicit outer Airbrush option, BOTH reviewed/identify
flags and exact expected live boot UUID / system_server pid / start tick
epoch, plus the actual current runner sensor-guard/guard-status.json path via --guard-status. The live guard must remain fresh READY (<15 seconds), exact same epoch, matching sensor table, 420+ seconds actual completed active observation, no sleep pause, exact before-airbrush accepted stage, uncancelled and uncompleted. Recheck before snapshot, immediately before marker, and after marker/remote epoch verification, immediately before dispatch. Missing/stale/STOP/wrong-stage proof refuses without PON. It verifies enforcing/root,
actual ELF notes (device-side digest and binary note independently),
canonical runtime DT, real SE18 FIFO adapter, no existing 0x66 client or
PCI endpoint and no earlier Venus module/attempt markers. Only bounded
standard root serial-number metadata is ignored in the DT equality check;
its value/fingerprint is not emitted. All other non-mutable reference
properties remain exact. Refuse malformed/unexpected data. Repeat the
full meaningful native pad snapshot and identity/epoch check immediately
before an exclusive same-boot host attempt marker and the single kernel
request. Recheck actual device epoch and notes AFTER the host marker fsync; an intervening reboot stops without a write, retaining the marker. The actual native write is also guarded inside the same Android shell by the exact boot/server PID/start ticks, kernel release and notes, root/Enforcing, Flame/sm8150/B-slot/boot completion, currently awake and unlocked state, unspent native result and absent Venus modules. A reconnect to a new boot cannot reuse the old authorization. Never remove the marker to retry, including if ADB is lost.

The native one-shot performs its own lifetime/ownership/physical
checks and temporary real-client admission. Report PMIC identity only
on actual kernel "pmic-revision-observed 0xNN and cold-restored", exact
same boot/identity/DT/SELinux, adapter still matching and client absent
after teardown. This is PMIC revision, NOT accelerator/PCIe/Neural Core
functionality. Kernel quarantine, unknown, missing client teardown, or
unverified ordinary failure is not qualified for joint Venus activation.
No auto root, reboot, module, GPIO, firmware, or arbitrary hardware
commands are issued. The outer host must still enforce awake/PM-epoch
stability and matching vendor/module pins; this helper is not standalone
authorization to run hardware.

25 local mocked ADB tests passed using actual final ELF notes and exact
R16 built DT. The actual native adapter-query shell body also passed in a
temporary pseudo-sysfs tree for absent, bound, unbound, foreign, no FIFO
and wrong driver states. Tests include read-only behavior, simulated
temporary client create/destroy and quarantine, exact root serial-only
canonicalization, malformed or extra DT fields, repeated pad plan drift,
root/notes permission, stale epoch, Venus markers/modules, uncertainty
and no-retry host marker. The actual same-shell dispatch body passed a positive synthetic sysfs/proc fixture, plus bad boot/PID/start ticks, root, policy, notes, slot, wakefulness, transition, lock, prior result and loaded-Venus negative cases; a transport reconnect between host check and dispatch is refused without a native request. The real live guard parser also passed all reviewed prefix modes, stale/future/cancelled/STOP/wrong-identity/wrong-stage/incomplete-window cases, and STOP during preflight and after the irreversible marker. Actual kernel late owner/rollback/source
negative fixtures passed separately. These are not actual phone boot,
suspend, physical identity or electrical qualification.
