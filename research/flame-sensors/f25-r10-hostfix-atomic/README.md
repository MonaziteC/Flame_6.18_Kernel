# R10 host-only atomic status publication repair (research source, HOLD)

Actual R10 logs show first OBSERVING guard-status.json created, exact R10
kernel, root transport, PID/starttime and reviewed R7 descriptor digest
matching. Subsequent OBSERVING status write failed in Windows PS5.1
SensorGuard.ps1 line342, File.Replace(tmp,dest,$null) ArgumentException
invalid path. Parent correctly STOP at sensor-stability, attempted=false;
no Venus gate load. This is a host bug and not evidence that the later
separately reported soft reboot was caused by this exception.

PS5.1/.NET Framework interop can bind null string as an invalid empty backup
path. Use a unique real same-directory backup per replace attempt. Temp opened
CreateNew, then closed before publication. On an existing destination, use
only File.Replace(temp,destination,real_backup), preserving atomic replacement
and compatible shared readers; first creation uses non-overwriting File.Move.
No delete-destination+move (non-atomic) fallback. Retry bounded; if source temp
disappeared during an exception, publication is unknown - STOP. After commit,
delete only invocation-owned backup(s), with bounded retry; nonexistent owned
backup deletion is a no-op, access denial cannot be mistaken for absent path.
Failure preserves temp/backup evidence, never bypasses the gate. If final
status publication fails, attempt the independent final report, mark STOP.

Existing -SelfTest now runs the real writer on Windows on 14 successive
status writes (first create, repeated replace, active old reader with matching
FileShare.ReadWrite|Delete, READY and STOP), independent final report and no
backup/temp artifacts. This is an actual Windows-compatible test fixture, not
a claim of execution: no Windows runtime available in research environment.
Parent can automatically run SensorGuard.ps1 -SelfTest before any device work;
it requires no adb and does not touch a phone. PowerShell grammar and actual
original and overlay manifest checks passed locally. Audit of final R10
entry-point PowerShell scripts found no other File.Replace call; existing
Common.ps1/guard-parent File.Move is new destination only and unchanged.

Independent source-overlay in patch/ (not delivered/installed): only amended
SensorGuard, new candidate-lock with changed Guard hash, updated invocation
README and full merged SHA256SUMS. Original release-lock stays exactly the
same (it pins the actual boot and vendor images); all kernel, DT, modules,
vendor artifacts, native probes, parent wrapper and Camera script unchanged.
Do not run R10 again until separate soft-reboot evidence reviewed by parent.
