# Paired early Flame sensor gate (ordinary SSC only; source candidate)

This supersedes the **inactive late-gate research checkpoint** in
research/coral-port/ssc-ready for a paired experimental boot. Do not apply
the older late listener timing. No system/framework alteration, CHRE/Oslo
change, LOWI/ADSP/CDSP/modem change, calibration export, physical persist write,
device test, normal boot test, or speaker action is part of this source work.

## Why the first HAL startup must not be late

Exact F15d current init.flame618.rc SHA
4e22e446af152be31b8026dba70c429a20c4efb831d8002c2228c09169ea7812
starts the four remoteprocs only at boot_completed. The exact stock
vendor.sensors (sscrpcd sensorspd) is early_hal, vendor.lowi and
vendor.sensors.qti class core, MultiHAL class hal. Actual F15d
sensors.ssc.so SHA d81b863ea87e144e5c78ae95c6025fa99ae6a6319eba66b88281599e8e5a44d7
factory has genuine initial registry lookup / timed wait and later SSR
reconnect, but sensors_hal::get_sensors_list at 0x532a8 returns cached vector.
PixelOS17 exact [SensorDevice.cpp](https://github.com/PixelOS-AOSP/android_frameworks_native/blob/seventeen-qpr2/services/sensorservice/SensorDevice.cpp)
blob f4d14bda6a02a99501f8d42e00d53f98dd0dac17 lines161–215 reconnects,
reinitializes the list, and LOG_ALWAYS_FATAL if the sensor list count or
handles/metadata change. An empty→nonempty list after framework init is
therefore NOT fixed by restarting HAL. No late restart is permitted.

Historical research/flame-diagnostic/ACTIVE-EDGE-ACCEPTANCE.md identifies
an older initial SLPI firmware -ENOENT, then boot_completed success.
research/flame-audio/r23-f14c/README.md identified a *different* ADSP early
calibration regression, not an SLPI early hardware failure. ACK
rproc_boot increments power usage even if already powered. Current normal
SM8150 SLPI has auto_boot true; its async callback invokes rproc_boot even
if the async firmware was NULL. sysfs offline does not prove no pending
callback. No repeated early/late writes, no normal auto-boot+manual-start
race allowed.

The separately reviewed exact-board kernel opt-in patch for ACK
3dd93d5f... must have effective qcom_q6v5_pas.flame_slpi_manual_boot=1
and the matching Flame compatible/model and physical SLPI node, excluding
XL and other DSPs. It provides the actual effective read-only attribute
/sys/devices/platform/soc/5c00000.remoteproc/flame_slpi_manual_boot = 1.
This is not just a guessed device-tree identity. The paired RAM boot also
must explicitly supply androidboot.flame_sensor_registry=1. Use a separate
experimental vendor, not this pairing on an ordinary kernel or baseline
vendor. Kernel build and module validation are independent gates.

PixelOS17 actual rootdir/init.rc blob af73792c030b728089637a21ce1066a4030d6603
has fs/post-fs/late-fs (class early_hal), post-fs-data, zygote-start,
early-boot/boot (class hal/core) ordering. post-fs-data is after normal
early FBE/Keymaster start and before first ordinary sensor HAL constructor.
The old experimental all-DSP early boot must not be reused.

## Exact source integration and state machine

Use corrected F15d strict base from property/graphics/socket remediation,
registry-seed-v3 source, ordinary sensors-only SDSP type/DAC, this
directory's early CIL (not the old late standalone CIL). This is an
engineering source-only configuration.

- Preserve real registry seed guard/copy in post-fs. It verifies physical
  persist mount source read-only, copies only required factory registry
  into guarded TMPFS, compares actual content and metadata, restores
  stock required RAM-only ownership/mode, atomically publishes and
  reopens verified inode, then sets exact vendor.flame.sensor.registry_ready.
  No late seed write, no raw factory payload sharing. The sensor listener
  separately authenticates and pins the RAM root.
- Merge sensor-seed-early.rc.in instead of the previous seed RC.
  Its separate post-fs-data action sets the first-HAL latch 0,
  starts vendor.flame-slpi-start **asynchronously**, exec_start read-only
  advertisement gate, starts one normal private vendor.sensors (its
  executable checks real early readiness and exits before any DSP call if
  false), exec_start read-only waiter, stops only the service selected by
  the exact enum with default vendor.sensors (the *new* listener), then
  sets release latch 1. This entire sequence is one action; no future
  property action is necessary for the barrier. Ordinary property service
  sets/read are serviced in a separate thread while exec_start delays
  init's action queue. The existing native HAL service and its normal
  first start are unchanged. A failed gate never holds the framework
  waiting for a future init action, never fakes sensor handles, never
  deliberately restarts the original HAL. A failed waiter explicitly
  stops just the private listener before normal release. The worker may
  remain in kernel D-state; no claimed forced cancellation.
- Apply late-slpi-row.patch on exact user's F15d init.flame618.rc file:
  validated against an independent private copy, only the prior
  remoteproc0 start line is removed. All other three DSP starts, ADSP
  recovery setting and unrelated RC lines remain. Retain old normal
  vendor image with its original startup for nonexperiment boots.
- Replace the single vendor.sensors stanza with this directory's
  vendor.sensors.sscrpcd.rc.in (includes bounded helper services). Stock
  sensors.qti, LOWI, multihal, CHRE retain original files and identities.
  An unpaired boot of the private experimental vendor is not supported;
  the original vendor is kept for nonexperimental use. The private
  listener uses only libflame_chre_sdsp.so private SONAME, which is not
  installed as a replacement for libsdsprpc.so or any common provider.

Worker runs as root UID/GID with no effective, permitted or inheritable
capabilities, separate precise domain. It verifies real SELinux Enforcing,
paired identity, effective marker, exact SLPI canonical name and offline
state, exact original vendor firmware metadata under RO ext4, and exact
state read/write FD inode. The real current RAM cmdline gives
firmware_class.path=/vendor/firmware and its initial ramdisk has no SLPI
firmware. The F15d actual /vendor/firmware/slpi.mdt 8380 and b00..b22
sizes/modes were inspected directly from the actual authorized image;
true mandatory MDT PT_LOAD b02..b20 match ELF lengths, b21/BSS and b22
legitimate zero. No file content is printed or modified. PixelOS17 exact
rootdir/ueventd.rc blob 510af972dfdb57b084741a49365eb8572e3d01a0 includes
/vendor/firmware; actual vendor RC adds firmware_mnt. Normal post-fs-data
comes after init's ueventd cold-boot-completion wait and vendor mount.
Kernel init_task.fs can be a different namespace due the earlier RAM
handoff unshare: actual direct kernel access is NOT assumed. Existing
possible ueventd fallback still works normally if files are accessible,
but firmware fallback can take 60s and a PAS ready-IRQ timeout is not
a bound on all kernel waits; firmware_mounts_complete is later in init.
Do not add an unexported platform init.svc.ueventd property read/trigger,
system property overrides or handoff edits to bypass these limits.

Before the single fixed state write, worker records attempted=1 through
its dedicated vendor property. No retry after any attempted result,
including short write/EINTR, timeout, crash, unknown or failed PAS. boot_ok
is set only after actual full successful syscall and rechecked running.
A definite pre-write early skip (actual marker/name/offline and
unattempted) may set safe_skip=1. Late baseline-only worker requires
safe_skip positive, init.svc.vendor.flame-slpi-start=stopped, release latch1,
boot_completed, no previous attempt/boot_ok, matching opt-in, actual
manual marker/name/offline and original firmware metadata again. It does
one normal previous-baseline SLPI start and does not activate the private
listener, retry an early attempted/unknown action, request SSC data,
change other DSPs or re-enumerate/restart Android HAL. No late fallback
from missing property alone or from a possibly existing D-state worker.

Advertisement gate runs normal system UID, separate read-only domain.
It waits for boot_ok+real SLPI running, secure manual marker and exact
native SDSP character node mode 0400/system:system and exact
vendor_flame_sdsp_rpc_device SELinux label. It gets metadata only, no
FastRPC device open. Own AF_QIPCRTR socket sends only filtered local
NEW/DEL_LOOKUP 400, instance field 1 (version1/instance0) and verifies
unique actual remote endpoint and end sentinel. No arbitrary request,
other node, subscription, or fake success. It rechecks seed/SLPI/latch
and publishes exact bool ssc_ready only on success.

Private listener independently checks paired identity, seed, real worker
and advertisement properties, release latch0, normal system UID and
early phase. It validates the real seeded root and uses actual
Sensors static PD attach and real default-listener registration ACK.
Eventfd must be a genuine open anon_inode:[eventfd]. Only then it sets
listener_registered=1. This is not a sensor result: domain sensors is
shared with LOWI/sensors.qti, but these original services start class
core after the early barrier and have no setter code. No other property
set right added. The real listener remains persistently available after
acceptance; first successful reverse invocation is logged separately.
The 180s observation is diagnostic only, never a timeout that kills a
valid accepted listener. Init's explicit stop on failed early waiter is
the only early failure-stop action; no retries or HAL restart.

Read-only waiter does not wait for a callback that the first client or
HAL might itself trigger. It checks real registration property and init
service running, real seed/SLPI/SDSP/early latch, and actual NS endpoint.
A genuine fixed SSC QMI one-time no-subscription SUID lookup for registry
(nondefault) and accel (default) requires exact response/client matching,
valid protobuf requested data type and nonzero SUID; default accel must
not be ambiguous. Each query uses a new finite ephemeral socket, closes
it, and retries at most once per kind only on empty/timeout (never on
protocol, permission, sender mismatch, state change, or deadline). No
stream or sampling in early startup, no direct radar/IR/gesture test.
Only both real nonzero events and final true seed/SLPI/registered/running
set finish_stop_service=vendor.flame-ssc-wait, selecting the already
finished waiter as the harmless init stop target. Missing/failed selector
defaults to stopping just vendor.sensors. The exact enum only has those
two service names, no arbitrary target. Source-only early admission is
not proof of first Android static sensor list or hardware events; those
must be checked after the first normal HAL list on a future approved boot.

## Strict permission boundary and verification

The gate never writes sysfs or opens the SDSP device, the worker never
uses QRTR/DMA/FastRPC or raw persist data, listener uses only the existing
sensors identity and narrow ordinary-sensor SDSP permissions. There are
only exact kernel sysfs name/state/marker leaf labels under the actual
Flame platform device bus name `soc`. ACK drivers/of/platform.c:132-135
explicitly sets bus_id="soc" for google,floral-sm8150; compiled platform.o
and real IMX363 platform symlink corroborate it, and the user's real
root observation on /sys/bus/platform/devices/5c00000.remoteproc showed
the paired manual marker = 1. DT node soc@0 is not the Linux device path.
The first combined test mounted the old vendor (/lp.block, slot _b),
not the combined candidate, so it did not test this sensor chain.
The previous candidate's derived soc@0 worker/gate path was nevertheless
wrong and would have failed closed. Before appending SSC fragments to an
independently verified current vendor base, run
`python3 retarget-flame-slpi-genfs.py <vendor-strict-base.cil>` (stdin;
stdout is candidate source, never edit input). This requires that both
existing canonical name/state genfscon rows are exactly the stock
sysfs_ssr labels and the old direct reader and dontaudit contracts match.
It replaces only their label token; no other genfs entries change.
The separate marker has exactly one new genfscon in early-gate.cil.
SSC leaf permissions retain the 17 old SSR readers' precise 8 perms,
the audio verifier's 3 old read perms, and inherited trusted platform
permissions; marker never receives these extra explicit reader grants.
A new actual vendor with a different policy needs new independent AV
and strict review before packaging. No broad path/alternate index/device
alias. If the actual path differs, stop rather than guessing.
New vendor internal exact typed properties
have explicit actor setters/minimal readers; no system policy modified.

Removing explicit vendor_init write from old gate policy is necessary,
but actual platform sysfs_type policy grants trusted vendor_init and
ueventd inherited state write as it already did on generic sysfs. The
first complete strict negative test exposed this real inherited grant;
we correct the independent audit hypothesis, not the platform or
sysfs_type label. The scoped audit prohibits unrelated domains from
writing the new state leaf; the sole new actual RC state write is the
fixed worker and prior direct SLPI RC row is gone. No false assertion
that all other platform domains cannot write, and no -N/permissive/
blanket access weakening. Existing audio/legacy reader permissions
remain as in the actual baseline.

Run verify.sh with existing NDK r28c aarch64-linux-android35-clang. It
builds both local helpers and host fixtures, no deployment. Source tests:
26 local ad/readiness fixtures, 39 new phase/QMI/metadata/attempt/late
overlap/failure stop/retry tests and a static exact init order check passed.
Actual ARM64 worker/gate, private listener and pinned private SDK link
through the existing NDK. Actual F15d camera candidate whole hash
3cb73fba55a3bcfc96c9076eab81bc70775b50fe350e0e9f824c5a2b143a69f3
and nine inherited stock files checked unchanged. The private library's
147 strong imports and helper/listener import sets resolve against exact
NDK API34/35 stub symbol/type/version tables; no live system Bionic link
or physical attach claimed. Full merged policy strict verification is
tracked independently, including negative assertions and actual AV
comparison. Never deploy source before the parent confirms all relevant
construction, strict policy and matched kernel/module gates.

Early experiment intentionally can add up to about one minute to failed
startup: registry service timeouts 3+8s, asynchronous SLPI worker is NOT
waited directly, advertisement monotonic 18s/alarm22s/init timeout24s,
waiter monotonic30s/alarm34s/init timeout36s. Ordinary combined budget
about 59s; service kill limits sum to at most about 71s if responsive to
signals, no hard guarantee for a kernel D-state. Success releases at once.
Do not interpret a persistent blank screen, USB unavailability or reboot
as a normal test wait. Stop/escalate with boot logs and pstore on abnormal
boot rather than repeatedly start/recover services. On first successful
normal desktop boot, verify actual Android sensor list and real physical
accelerometer, gyro, light/proximity/magnetometer events through normal
SensorService/approved sensor app; no metric invented from SUID, callback
or logs. Camera test remains independent. CHRE, Soli, face authentication
and audio are not enabled by this sensor gate.

