# R9 one-shot native Venus Windows orchestration
Source-only companion for final R9 kit, no device execution here.
Place Test-R9-Venus.ps1 at Flame-R9 package root together with the final
Common.ps1, Test-R9-Camera.ps1, candidate-lock.json, release-lock.json and
reviewed modules and Venus/ folder. Parent must rehash the entire package
after staging; no unfinalized or copied previous R7/R8 kit.
Exact user invocation from platform-tools after stable desktop in R9:
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R9\Test-R9-Venus.ps1 -Serial FLAME618 -CandidateLockSHA 3437ebd226e0d67540af61df18834d6194e255a8edc010ea35b6e2e294b79d74`
Serial must be actual authorized Flame serial. The lock digest is independently
provided from reviewed artifact; don't compute/accept an unknown substitute.

The wrapper executes camera diagnostic before native gate; one human ROOT
approval only if initial uid !=0, delegated to camera child (ordinary shell
synthetic test first, root then trace if allowed). No root retry if unavailable.
User verifies working sound and motion plus closed camera and types VENUS456.
Then actual SSC/SUID, four running remoteproc, stable >=5min, Enforcing, signed
Venus FW, local/remote artifacts, disabled direct DT, no early driver and exact
gate/IOMMU assertions. Live dmesg captured to PC before module action (line cap
50k, unexpected termination/overflow = STOP), one host/remote marker per boot.
Exactly one gate, one native core456, one native decoder, no C2 opt-in, encoder
or reload. Existing reviewed V4L2 Probe-Venus script reports real H264 frames,
not just readiness. Failure stops and retains logs/pstore (bounded), modules
and attempt marker; no automatic reboot, flash, rmmod or unbind. Optional GCam
post-check is distinct from native decode and does not prove C2/GCam success.
No Android C2 activation or separate Camera2 RAW probe in this wrapper.
Static grammar parse and actual local candidate-lock digests verified. Windows
PowerShell runtime/real phone not available in research environment.
