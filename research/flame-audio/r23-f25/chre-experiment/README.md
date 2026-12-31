# Flame native CHRE candidate (independent research; not in R7 boot package)

## Objective and known evidence
R6 actual Android sensor inventory enumerated the MAX11261 raw grip sensor
(33172001, four-channel data in the Coral Linux example); the ordinary sensor
path now exposes real accelerometer, gyro, magnetometer and pressure samples.
The Java Elmyra client does **not** consume the raw Android sensor. It initializes
a ContextHubClient from the first real hub; the user's empty-list exception
matches the original [client](https://github.com/LineageOS/android_packages_apps_ElmyraService/blob/baab2beb/src/org/protonaosp/elmyra/ElmyraService.kt#L82).
Its real nanoapp identifier is 0x476f6f676c00100e, version 3 in the exact vendor
header. Oslo is 0x476f6f676c001014, version 5; both are in the existing preload
manifest. Neither is reconstructed or included. The
[Coral 6.17 notes](https://github.com/HemangKumawat/omarchy-mobile/blob/coral-bringup-docs/device/coral/NOTES.md)
prove Linux QMI raw ADC streams and radar, not Android CHRE or gesture callbacks.

Exact authorized R5 vendor daemon SHA256
9ca0448b7d7f9abf385b5b18b636d564a59c026e560331a637d48998fad2837a
(verified by read-only debugfs from R5, and R6's audit shows no change).
AArch64 CHRE daemon directly needs libsdsprpc.so and imports exactly three
symbols from it: remote_handle_open, remote_handle_invoke and remote_handle_close.
Old vendor provider uses legacy UAPI; native node now has R6 exact 0400
system:system, and only existing sensors domain is permitted. ContextHub daemon
runs as AOSP context_hub (1080), not sensors. Its original AIDL v5 HAL and socket
are already present. No system image or new fake HAL is appropriate.

## Boundary and transport
Build a **second**, isolated libflmchre.so from the pinned R6 source and Qualcomm
snapshot. This leaves R6's working libflame_chre_sdsp.so, flame_sscrpcd,
gate, original libsdsprpc.so, audio, GPU, and physical persist unchanged.
The three exported functions accept only exact Flame/opt-in/real registry +
registered native listener and correct context_hub UID/GID, actual expected node,
one sensorspd selection and one real chre_slpi module. Select does NOT advertise
an attach. Method 5 input length, method 2 and method 0 follow the exact generated
stock stub; methods 1/3/4 and method 5 are allowed in the correct lifecycle.
The actual daemon's method callsites in the original stripped AArch64 ELF match
SC 0, 0x01000000, 0x02000000, 0x03000000, 0x04010200 and 0x05020000.
The wrapper passes real RPC errors through, including DSP exiting; rejects
wrong handles, unknown methods, oversized payloads and method ordering. A 12 s
SIGALRM bounds actual startup attach/time-sync/reverse monitor/start; timer
cancels only after actual start returns 0. This is not a timer for the lifetime
of the daemon, and not a fabricated hub-info response. Source is based on the
[exact PixelOS daemon](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/msm/daemon/fastrpc_daemon.cc#L48-L79)
and [generated QAIC stub](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/msm/daemon/generated/chre_slpi_stub.c#L495-L563).
Internal Qualcomm calls compile with renamed private symbols; they do not
accidentally re-enter the AP wrapper. SDK reverse builtin module registrations
remain, but arbitrary DSP-selected host dlopen is refused. CHRE file path
gate admits only real read-only vendor DSP/RFSA paths through openat2; no
registry read/write, socinfo, config, physical persist, symlinks, traversal,
or additional mount access. Separate existing sensors process owns registry.
No raw sample, hub, or gesture is invented.

Existing Flame DTS already has SLPI SDSP contexts 1/2/3. No extra kernel patch
is justified before real second-process attach; separate SID allocation and
DMA aperture must be verified on phone. Do not write remoteproc state again if
attach fails, and do not add a fake FastRPC device or relabel unrelated devices.

## Offline rebuild (independent, not deployable yet)
Required: exact successful R6 generated source directory (camera-ssc R6
socfix2 source), local Qualcomm fastrpc at
84e3eff90ab902b39ec07eb1b4a87d796b507fcc; NDK r28c.

    python3 build.py --r6-src /path/to/R6/generated-src --upstream /path/to/fastrpc --ndk /path/to/android-ndk-r28c --out new-build
    cc -std=gnu11 -pthread -I fixture_inc -I /path/to/fastrpc/inc test_boundary.c -o fixture-boundary
    ./fixture-boundary
    python3 test_paths.py new-build/src
    python3 rebind.py /path/to/original/chre_daemon_msm new-build/chre_daemon_msm new-build/libflmchre.so

Original daemon and vendor files are authorized local inputs only; they are not
included with source. For a production source build use the normal CHRE Soong
module option `chre_daemon_dsp_library` for this new unique vendor module;
the supplied rebind tool is an incremental equivalent for the exact checked
vendor executable. It validates ELF dynamic sections, exact target SHA, one
DT_NEEDED string with equal length, independent import/dependency verification,
and only changes that one string at file offset 0x2bf1. No change to global
libsdsprpc, other consumers, existing ELF code, relocations, or section layout.
The rebind changes the executable bytes, so the previous Build-ID cannot be used
as evidence of the changed binary hash. Never distribute this proprietary
rebound daemon; rebuild locally from the user's existing exact image.
The private candidate has AArch64 ELF NX/RELRO/NOW, four dependencies
libdl, liblog, libm, libc and **only** three exported functions. Its native
Bionic import and ABI checks are offline, not a real Android loader run.
Use existing BSD upstream notice produced by the builder.

Offline final provider:
- libflmchre.so 415920 B SHA256 377753860aa5d0f57f3dd5a3be12cd4985b35b133747ac4fe1cc0c880bbc743f
- optional private locally generated daemon 271160 B SHA256 438bc7c56beca1a080dccd74a149279eb664353a80b8f6daf3658c8f54208910.
- Fixture boundary and path tests pass. Original daemon all imports unchanged;
  exact original DT_NEEDED order except the one private provider replacement.
- No hardware, Android Binder/hub client, ST, radar or gesture test executed.

## Policy and timing: remaining integration blocker
R6 deliberately grants native SDSP only to sensors, exact five ioctl codes,
and system DMA heap allocation only. The private CHRE DAC and type-specific
exception are therefore necessary for future integration, but NOT deployed.
The proposed CIL (policy.cil) has only the 7 exact additions for chre:
native node read/ioctl, exact xperms, system DMA heap read/ALLOC,
and three status type reads. No registry write/read grant, no status writes,
no blanket domains, no kernel or global policy relaxing, no permissive.
R6 ueventd becomes 0440 system context_hub only in a future approved variant;
gate's exact node metadata check must be updated in the same variant, else SSC
fails. Existing R6 DMA heap DAC 0444 remains unchanged. Existing original role
and properties are retained. Effective merged AV checks verified pre/post
scope and unchanged sensor access. Strict baseline has 14 historical
neverallow/xperm assertions (19 rule pairs) and remains a non-clean policy.
Use verify_policy.py to compile against the exact owner-local split policy;
the -N invocation is ONLY a scratch host AV database after strict comparison,
never a device policy, never a release deliverable.

R6 timestamps gate 47.913 s, listener start 50.114 s, waiter 50.707 s,
MultiHAL 51.631 s. The future CHRE service should start asynchronously once
real listener_registered/ssc_ready/registry_ready=1, before or while
ContextHub HAL performs real initial query; leave it oneshot, disabled by
default and no blind restart. See init-delta.txt. Do not wait for desktop:
the [PixelOS Android17 ContextHubService constructor](https://github.com/PixelOS-AOSP/android_frameworks_base/blob/seventeen-qpr2/services/core/java/com/android/server/location/contexthub/ContextHubService.java#L447-L472)
caches IDs once, and the original [HAL](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/hal_generic/common/hal_chre_socket_connection.cc#L51-L85)
waits ~5 s for daemon socket and ~5 s for HubInfo. If CHRE is late, an empty
list may persist even after daemon startup. Do not add an unbounded init wait
or invent a HubInfo. A future boot must prove real HubInfo, original nanoapp
load, actual Elmyra recognition, unchanged SSC, and 10 real squeeze/release
triggers plus negative no-squeeze/disabled controls. Real Oslo additionally
requires real Knowles SoundTrigger ODSP, absent from R6; CHRE alone cannot
fix it. No global sensor alias, fake gesture injection or SoundTrigger mock.

## Publication boundary
Publish ONLY README.md, build.py, prepare_native.py, boundary.h,
flame_chre_boundary.c, rebind.py, test_boundary.c, test_paths.py,
fixture_inc/android/log.h, fixture_inc/sys/system_properties.h,
policy.cil, audit_policy.cil, verify_policy.py, init-delta.txt and
source.sha256 / concise authored verification summary. NO policy-audit/
(original split policy and scratch compiled audit files), NO build/, vetted/,
final/, files under obj/, ELF, daemon, firmware, user logs, calibration, or
generated proprietary artifacts.
