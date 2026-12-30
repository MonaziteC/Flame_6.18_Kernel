# Flame native SSC readiness gate — experimental source only

This is a deliberately paired RAM-boot/vendor experiment for the owner’s Pixel 4
(Flame), not a default vendor install and not a physical-sensor success claim.
No device action, partition modification, DSP restart, HAL restart, firmware,
calibration export, property spoof or system/framework change is performed.

## Current evidence and remaining gate

F15d raw vendor inventory SHA256
deecd2e72a689433c8e6b3a291fd91e854da2b286197ce69b793899a0963e589;
the camera candidate retained these sensor/CHRE/SELinux bytes. Actual
init.flame618.rc SHA256 4e22e446af152be31b8026dba70c429a20c4efb831d8002c2228c09169ea7812
starts all four remoteprocs at sys.boot_completed=1. vendor.sensors starts
early_hal, vendor.sensors.qti core, multi-HAL hal, CHRE late_start. Preserve
the four DSP starts. The old vendor.lowi invokes sscrpcd without sensorspd and
is not the vendor.sensors instance; leave LOWI and all other services alone.

The true Rust kernel boot log shows UID2000 Enforcing, both ARM ABIs 65 checks
passed/0 failed with two denied bare ashmem opens each; the boot-UUID ashmem
node has identical rdev and correct ashmem_libcutils_device label, both ABI
legacy ioctls/mmap and memfd 7680-byte truncate/seals are real, and memfd
SCM_RIGHTS data passed in both directions. Bare ashmem_device open is
intentionally forbidden by Android platform domain.te; do not widen it. This
does not prove direct raw cross-ABI because that original test selected the
bare node. Current F15d lib64/libcutils.so and lib/libcutils.so match the
previous disassembled PixelOS 17 selection: true sys.use_memfd forces memfd,
otherwise the automatic API threshold is vendor API >=202604, device API>=37
with memfd_class capability. Actual vendor.api_level=29, board.api_level=202604,
product.first_api_level=29, SDK37. Legal removal of the inherited two vendor
setprop commands for sys.use_memfd and their violating setter rule is
separately handled by the strict policy work (do not set a new override).
With no forced=true, these actual libraries select native boot-UUID ashmem
naturally. Existing effective AVs in exact prior policy: sensors, chre and
hal_sensors_default may open/read/write/ioctl/map ashmem_libcutils_device, not
open ashmem_device. No raw permission repair is needed. Ordinary SSC QMI
transport and our private FastRPC provider use native QRTR and the actual
nonsecure DMA heap, not this ashmem UAPI. The shared-memory fix alone does
not produce SSC events.

The earlier root diagnostic returned real QRTR SSC service 400 v1 instance0,
QMI/SNS ACK success, and an empty default accel SUID event. These are evidence
of DSP transport, not physical sensor enumeration. Do not ask to repeat that
unchanged test before registry initialization actually changes.

## Exact opt-in source integration

Use the accompanying vendor registry-seed-v2 source: it starts only for
androidboot.flame_sensor_registry=1 and Flame, mounts/reuses the verified
physical persist read-only mount without writing it, copies only factory
sensor registry to guarded TMPFS, checks byte and metadata readback, atomically
publishes and verifies actual inode, then sets vendor.flame.sensor.registry_ready=1.
A failed/partial seed never arms this readiness gate. The existing private
listener in research/coral-port/oslo independently validates and pins the
trusted RAM registry root, constrains reverse paths, performs actual Sensors
static PD attach/registration, and requires a real callback within its own
bounded startup. Do not enable or duplicate it before this gate.

In a **separate opt-in experimental vendor source build**, replace the SINGLE
vendor.sensors service stanza using this directory's
vendor.sensors.sscrpcd.rc.in (instead of the older inactive Oslo template).
The vendor.sensors service is disabled/oneshot; an ordinary unpaired boot of
this experimental vendor does NOT start the former legacy listener. Keep the
ordinary vendor image unchanged for nonexperiment use. This does not replace
the lowi daemon, ADSP/CDSP/modem or CHRE services. The new init action waits for
the existing boot_completed condition AND the actual seed-ready property
AND the original boot opt-in/device identity. The dedicated gate service runs
as normal system UID/GID, no capabilities, once only with a 35s init timeout.
It has a separate type transition under init, not a shell tool or impersonation
of the existing HAL. Gate binary builds against vendor libc/liblog; actual
installed dynamic loader/ABI must still be verified before deployment.

The native gate first rechecks exact boot opt-in and actual seed-ready.
It checks the expected mainline canonical SLPI name/state leaves derived from
ACK 3dd93d5f... DTS soc@0 (no reg), of_device_make_bus_id kbasename of the
bus node fullname, child remoteproc@5c00000 translated address, class-device
glue directory, and the owner's real device capture indexed remoteproc0
name=slpi. The actual canonical sysfs symlink target has **not** been read on
this phone. The exact source-derived path is
/sys/devices/platform/soc@0/5c00000.remoteproc/remoteproc/remoteproc0/{name,state}.
Open only under pinned sysfs O_PATH + openat2 BENEATH/NO_SYMLINKS/NO_XDEV,
verify sysfs type, regular two files and exact newline-delimited slpi/running.
No alternate remoteproc index/path; absent path or unexpected state may wait
only within the global bound or fail. No state writes. The old F15d CIL
/sys/devices/platform/soc legacy label entries are kept byte-for-byte; only
two candidate soc@0 leaves gain narrowly named labels. Existing vendor_init's
exact state write is retained to avoid breaking the original boot-completed
SLPI start; gate is read only. No legacy sysfs_ssr or generic sysfs file reads
are granted to the gate; normal generic directory traversal is inherited
from platform. No new audio rights or old audio reader permission changes.

Only after real SLPI running does the gate open its own native AF_QIPCRTR
datagram socket under dedicated vendor_flame_ssc_gate domain. Its local NS
NEW_LOOKUP and DEL_LOOKUP exact filter 400/instance field 1 (version1,
instance0) uses the pinned kernel QRTR ABI, no QMI query to the remote DSP,
no sensor subscription, no FastRPC/PAS. Validate exact local NS origin,
20-byte NEW_SERVER message, distinct valid remote endpoint, exact service
and instance, and the zero sentinel that terminates the initial server list.
Ambiguity/malformed frames stop; no result or missing sentinel causes only
bounded retry. Identical retransmission does not create another endpoint.
Remove the exact lookup, close the client, recheck seed and SLPI state, and
only then set vendor.flame.sensor.ssc_ready=1. This is a distinct nonpersistent
exact bool property with dedicated internal type/sole gate setter (trusted
platform init remains the property service); vendor_init reader only. No
other production/vendor domain is granted a setter. Both opt-in and seed
checks remain in the start trigger. The gate has 25s monotonic budget, a
30s unblocked SIGALRM and service timeout. Successful advertisement is
merely transport readiness to permit one listener attempt, not sensor
registration. Actual listener validates RAM root and real reverse invocation.

## Stock HAL timing is still a separate acceptance gate

Read-only static audit of actual F15d sensors.ssc.so
d81b863ea87e144e5c78ae95c6025fa99ae6a6319eba66b88281599e8e5a44d7
and libssc.so bafc4ec47312ef93bed0462d16941b3de5d67ecf03281b64e5308bc8fd64b1a6:
sensor_factory::is_registry_up (0x45164) has a genuinely bounded registry SUID
lookup loop at 0x45334–0x45420 (counter initialized 81, decrements per lookup,
1s timed condition wait and 0x0ee6b280 ns sleep); qmi_wait_for_service
(0xddf0) registers a real QMI service notifier and waits a finite number of
5s/500ms intervals, with a separate SSR error reconnection path. The singleton
sensor_factory constructor at 0x4597c checks registry readiness before
discover_sensors and retrieve_attributes at 0x459e0/0x459f0. Crucially,
sensors_hal::get_sensors_list at 0x532a8 derives count and pointer from the
cached vector at this+0x118, and sensors_hal::get_instance is a singleton.
The normal HAL getSensorsList call does not freshly enumerate SSC every time.
SSR rediscovery/reconnection code exists for previously instantiated sensors;
we have NOT established that an initially empty static sensor list
automatically repopulates. No active SSR trigger or forced restart is allowed.
Do not delay or disable original HAL at sys.boot_completed by guess, because
framework boot may depend on its service. Preserve stock HAL startup while
validating actual native listener+registry. On a future approved single boot:
verify seed/SLPI/advertisement and real listener register+successful reverse
invocation, then real nonzero accel SUID and safe bounded accelerometer
data through the already audited native QMI probe, and inspect the existing
normal Android sensor registration/events. If native data works while the
Android static list remains empty, separately fix/prove HAL initial
enumeration/reconnection timing with actual source; do not fake sensor
status or bypass service restrictions. CHRE nanoapp, Soli gesture and face
authentication are separate later steps, not enabled by this gate.

## Offline validation

Set NDK_CC to aarch64-linux-android35-clang from existing NDK r28c, run
verify.sh in this directory. It uses a private temporary scratch directory and
compiles host fixtures and ARM64 PIE (-Wall -Wextra -Werror). It does not run
the Android binary. Current host fixture count: 26 real control-flow/parser
checks, no device simulation claimed. A separate full strict secilc35 compile
against the exact ten actual platform/product/vendor/odm components, corrected
F15d base, registry-seed-v2, private SDSP specialization and all negative
assertions, including this gate, returned 0 (no -N; output discarded).
Independent host effective-policy checks confirmed old generic/legacy AV
matrix, original vendor_init state write, both gate leaves read only,
gate sysfs generic/SSR file reads denied, gate local QRTR create/bind/read/write/
getattr allowed but ioctl/connect denied, partition/DMA/FastRPC and seed
setter denied, only the dedicated gate can set the new vendor readiness bool.
Actual runtime SELinux/kernel sysfs/QRTR and Android linkage remain to be
checked under the real normal service context; host policy success is a
necessary gate, not a phone result. No binary policy or proprietary ELF is
included in this source change.

