# R9 manual preview / RAW diagnostic collection (Windows PowerShell 5.1+)

Install this source script next to the final release's reviewed `Common.ps1`
and SHA-pinned `release-lock.json`. Optional exact synthetic allocator binary
is `flame_r16_probe` (315296 bytes, SHA256
`9132662b8dc5d83f155da20db7d1650b295a5362e0cbfb4216cc76d2d555ad20`).
The actual `adb.exe` is the existing platform-tools file one directory above
Flame-R9. No Python runtime required. Confirm device is already in the desktop
on matching R9 RAM boot and matching vendor_b. Close camera/video clients.

```
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-R9-Camera.ps1 -Serial FLAME618
```

Only if the user explicitly authorizes an adb root restart for this one run,
add `-AllowAdbRoot`. If adbd is already root no restart occurs. The normal
shell synthetic allocation test runs before any root attempt, and only with
actual shell UID 2000/domain `u:r:shell:s0` and exact five verified vendor
payloads. If not accessible, skip; permissions and namespaces are not changed.
The script never automatically invokes adb unroot. If a larger joint
orchestrator uses this test, delegate root only here and never retry later if
that single request failed.

When prompted, manually open an ordinary camera preview for 5–8 seconds and
close it, without taking a photograph or recording. The script never starts,
stops, installs or configures apps. No Camera2 RAW app is installed. It records
exact kernel/slot/payload identity, stable boot_id/system_server PID, Enforcing,
non-image internal RAW16/NV12 diagnostic aggregates, scoped relevant crash
representatives, counts of camera service events, and (if already allowed)
exact per-instance CSID/VFE timing trace. The 20-second manual window does not
prove a camera opened: required distinct valid paired samples are evaluated
separately. Return code 0 only means stable completed manual test window and collector/cleanup verified with no synthetic allocator failure; routine SKIP is permitted. Real FAIL, timeout, lost collector, leftover trace instance or probe file, or unstable state returns 4 and blocks the next risky Venus step;
`DualTransport`, `SyntheticAllocator`, timing matches and UNPROVEN fields are
separate. RAW capability remains OFF. GCam, physical SOE, applied sensor
settings and actual same-device calibration are not declared working.

Uses explicit selected ADB serial and exact release lock, bounded overall
120s host deadline with 30s cleanup reserve, bounded dual-stream subprocess
pumps (first and last bytes with explicit omission), synthetic alarm 12s/host
18s, one unique tracefs instance/one event only, exact wall-clock anchor or
fresh trace-match fallback. Finally stops/disables/removes the instance,
terminates log streams, removes only its pushed probe, verifies stable state.
No global ftrace changes, image/MediaStore, root permission policy, flash,
reboot or vendor changes. The result log contains only approved diagnostics;
unrelated crash text is discarded. If device disappears during cleanup, log
that instance may remain until a deliberate RAM recovery; do not attempt an
automatic reboot or repeat hardware test.

Validation: independent source peer review, PowerShell tree-sitter syntax
parser (0 errors), static safety assertions, synthetic log parser fixtures.
Windows/PowerShell 5.1 runtime and real device have not been executed in the
build environment. This source is not an execution or hardware pass.
