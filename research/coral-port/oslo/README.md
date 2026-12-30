# Flame/Oslo: opt-in vendor CHRE transport (source-only, offline)
**Not integrated, not a phone test package.** This is an ARM64 vendor-library
candidate for the existing CHRE process only. Do not copy it over
`/vendor/lib64/libsdsprpc.so`, install firmware or flash an image. Does not
enable the radar, change which regions permit Motion Sense, or identify faces.

## What Coral actually contributes
At [74003ead, Notes](https://github.com/HemangKumawat/omarchy-mobile/blob/74003ead2f1ba715bdac45d4a1fcce2a2a04b131/device/coral/NOTES.md#L242-L266) the author reports Qualcomm SLPI + FastRPC + QMI SSC, seven sensor streams and
the BGT60TR13C. The [rootfs switch](https://github.com/HemangKumawat/omarchy-mobile-coral/blob/b7490b47fad22d62d87c1566a769741ca15e245e/tools/build-rootfs.py#L270-L275)
only writes a Linux profile gate. Neither is an Android Motion Sense gesture.
We reuse the **mainline SDSP transport**, not XL GPIOs, its board identity,
regulatory state, Linux UI, daemon, factory sensor values or firmware.
A genuine SSC radar event, successful CHRE start, loaded nanoapp, and an
Android gesture are distinct outcomes.

## What is pinned in Flame
The documented F15 recipe moved all four remoteproc starts to post-fs-data.
The owner's later direct capture shows init.flame618.rc SHA 4e22e446...
differs from our reconstructed F15 recipe. Thus the *real installed*
DSP start ordering remains unconfirmed. The individually inspected CHRE,
SSC and sensor HAL RC hashes matched. An old boot_completed startup race
does not justify removing oneshot, forcing a DSP restart or adding a retry loop.
Image and component checks are in verify_contract.py. F6 bytes for the objects
listed there are unchanged in the two F7 volume edits and the three F15
board-RC/display-property/audio-helper edits. Use the F15 full SHA where possible.

* Original vendor `chre_daemon_msm`, SSC default listener and both word-size
  SDSP libs already exist. CHRE manifest v5 and `IContextHub/default` exist.
  Its service is late_start/oneshot with the normal context_hub account.
* `preloaded_nanoapps.json` lists oslo. Its 40-byte NANO header identifies
  `0x476f6f676c001014` v5, the DSP ELF references `libchre_slpi_skel.so`.
  No new nanoapp, APK, manifest entry or permission is warranted.
* The OEM ARM64 CHRE daemon and SSC listener both directly depend on
  `libsdsprpc.so`. Their complete strong import intersection with its exported
  symbols is exactly `remote_handle_open/invoke/close` (all FUNC).
  `sscrpcd` uses dlopen on the OEM listener and resolves
  `adsp_default_listener_start`. A DT_NEEDED scan of sscrpcd alone misses this.
* Both original SDSP libs name legacy `/dev/sdsprpc-smd` / adsprpc-smd
  rather than `/dev/fastrpc-sdsp`; strings are evidence of a mismatch, not
  proof of which path a live process took. **No device-node symlink**: ACK
  expects `_IO('R',8)` for ATTACH_SNS, `_IOWR('R',3, …)` for INVOKE and
  its own invoke structures; the new lib implements those explicitly.
  The two aligned 64-bit pointer/length, signed fd, attr fields form the
  24-byte argument, and the invocation header is 16 bytes in ACK/Qualcomm.
* Only the included private library uses Qualcomm [84e3eff](https://github.com/qualcomm/fastrpc/tree/84e3eff90ab902b39ec07eb1b4a87d796b507fcc),
  the Android/NDK branch of its upstream build manifest, SDSP domain 2.
  Three strict changes in this private build: require successful sensor-PD attach on
  target ACK (`EINVAL/ENOTTY/ENXIO` are not success); when opening the
  declared device, only an **absent** secure node permits trying the normal
  node, never a permissions failure; and a denied/missing F15 system DMA heap
  stops allocations instead of falling back to a different ioctl allocator. Library path excludes current directory;
  only the existing vendor DSP dirs are configured. This is not a generic
  lib change for all Android services. Upstream notices are carried into output.

## Reproduce without a phone
Requires Linux, Python 3.11+, git, GNU readelf, e2fsprogs and Android NDK r28c.
Run against a locally available upstream Git clone and the owner's authorized
raw F15 vendor (the exact F6 development predecessor is also explicitly
identified and labelled by the verifier). Output must be a new directory.

    python3 build_private_sdsp.py --upstream /path/to/qualcomm-fastrpc --ndk /path/to/android-ndk-r28c --out /tmp/flame-chre-lab
    python3 verify_contract.py --vendor /path/to/vendor_Flame_R23-F15.img --so /tmp/flame-chre-lab/libflame_chre_sdsp.so --bionic /path/to/android-ndk-r28c/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/34 --provider-kind ndk-stubs

Results: 45 upstream C units linked ARM64/API34, candidate's only shared deps
are liblog/libdl/libm/libc, private SONAME, NX/RELRO/NOW, no RPATH or RUNPATH.
141 distinct strong imports resolved vs API34 NDK stubs including symbol types
and version suffixes. These are stubs, **not** the running OS libraries.
If exact extracted ARM64 Bionic/APEX and liblog libraries are available, put
the actual libc.so, libdl.so, libm.so and liblog.so in one host directory and
rerun with `--provider-kind device-copy`. Nothing is pushed to a device.
No system/provider image was available for that last check in this build.

## Existing build hook, opt-in only
Verified [PixelOS CHRE Android.bp:1454](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/Android.bp#L1450-L1460):
the vendor binary chooses the DSP library through a Soong configuration
variable. Stock [flame/device.mk](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f04/flame/device.mk)
selects `//vendor/google/flame:libsdsprpc`. In an **isolated vendor build**
copy the supplied Android.bp.in as Android.bp and the private build output
and LICENSE.upstream.txt to `vendor/flame/experimental/oslo_sdsprpc/`, and
inherit `flame-chre-private.mk` *after* the stock setting. Build the ordinary
`chre_daemon_msm` in the matched PixelOS tree. Compare readelf:
private DT_NEEDED replaces only the OEM DSP provider in this vendor executable;
there must not be two providers in that process. No ELF patching, linker-env
overrides, common library substitution, system/product/APK changes, or service
permission widening. No full OEM Android build was executed by this recipe.

## Integration gate (not yet passed)
1. The OEM sensor reverse listener is a separate process. Its 3 host ELF imports
   match, but its in-DSP protocol and reverse RPC registry semantics, correct
   SDSP process/domain, boot order and enforcement must work first. This work
   deliberately does not redirect the listener or package two competing listeners.
2. The inspected F15 vendor RC/file-contexts contain legacy node mappings, not
   a dedicated upstream SDSP mapping. The vendor policy includes CHRE read/open/
   ioctl on the OEM QDSP type, which is shared with other consumers; this **does
   not imply permission** on the real upstream node or every ioctl. Do not apply
   that label globally or alias it. Verify physical node label/DAC, regular
   service UID, kernel file opens, DMA-heap/SELinux access and exact ioctl
   under the owner's existing Enforcing policy. No policy is relaxed here.
3. Matching full OS vendor link, actual loader, native listener plus calibration
   and regulatory eligibility are required before any real gesture claim.
   For an approved boot collect only the existing services' **read-only** state:

       .\adb.exe -s FLAME618 shell getenforce
       .\adb.exe -s FLAME618 shell getprop init.svc.vendor.chre
       .\adb.exe -s FLAME618 shell getprop init.svc.vendor.sensors
       .\adb.exe -s FLAME618 shell ls -lZ /dev/fastrpc-sdsp /dev/fastrpc-sdsp-secure /dev/dma_heap/system
       .\adb.exe -s FLAME618 shell dumpsys contexthub | Select-String '476f6f676c001014|hub|nanoapp'
       .\adb.exe -s FLAME618 logcat -d -s CHRE | Select-String 'sensorspd|time sync|reverse monitor|CHRE started|nanoapp'

   A preloaded-ID entry alone isn't proof the app is live. The SDK may return
   success on `createstaticpd:sensorspd` after only selecting a PD; in this SDK
   the workhorse attach happens on the first real operation. Thus a logged
   `Successfully opened remote handle for sensorspd` is not an attach ACK. Check actual hub/session
   and **loaded** app v5, successful normal CHRE time sync and messages, real
   supported hand gesture and no cold-boot regressions. No direct radar trigger,
   fake framework condition, forced property, register poke or RF transmission
   test is included. An ineligible region is not a driver defect.

## New F18 real boot evidence & SSC provider revision
The owner's F18 diagnostic explicitly found all four DSPs running,
`/dev/fastrpc-sdsp` mode **0600 root:root**, an empty Context Hub listing
and no sensor entries. F15 originally assigns no DAC/SELinux mapping for
the native nodes. This proves a native access mismatch in addition to the
incompatible old vendor UAPI, rather than a firm conclusion based on node
names. The actual OEM ARM64 library's ioctl call sites employ 0xc0045208
(GETINFO), 0xc0285206 (INIT), 0xc0045205 (SETMODE), 0xc00c520c (CONTROL),
consistent with [Google 4.14 adsprpc_shared.h, 82a738b3](https://github.com/aosp-mirror/kernel_msm/blob/82a738b32e3f715728b846f8908083286287cb06/drivers/char/adsprpc_shared.h).
ACK's commands use different meanings and sizes; no valid ABI exists by
aliasing device names alone.

The ordinary real `sensors.ssc.so` loads QMI `libssc.so` / `libsnsapi.so`.
The optional low-latency `libsns_fastRPC_util.so` in both ARM sizes separately
loads libsdsp/adsp variants, obtaining rpcmem_alloc/free/to_fd,
remote_register_buf/remote_register_buf_attr and remote_handle open/close/invoke
via dlsym; we intentionally neither override these opaque libraries globally
nor claim full low-latency/OEM sensor support. The ordinary QMI path must
prove actual SSC discovery/events before implementing the optional path.
Original `sscrpcd sensorspd` executes `libssc_default_listener.so` via dlopen;
that listener uses `adsp_default_listener`, method 0, no scalar buffers
(confirmed on owner's exact image), then the geteventfd transport operation.
`flame_sscrpcd` uses the public upstream 32-bit stub for that registration,
with SDSP sensors PD only (not arbitrary attach/create). It selects PD, then
checks the real register call; success of the first local name selection is
not an attach ACK. A native event descriptor is obtained from the real
listener. Startup calls are constrained by a 30 s alarm. Actual successful
`mod_table_invoke` dispatches in the upstream reverse listener are counted,
not a fabricated status. The paired early experiment in `../ssc-early` gates actual registration and a valid eventfd before first HAL, with an independent real fixed SUID waiter. A missing callback at 180 s is diagnostic only after successful early acceptance; do not self-terminate a registered listener before a legitimate client can invoke it. Init stops only the private listener when the early waiter fails, never retries it or restarts the ordinary HAL. A genuine callback
only proves reverse messaging, not the invoked operation's exact firmware
semantics or SSC sensor events.

The private `apps_std` path functions now use constrained descriptors. This
translates the observed stock SLPI `/persist/sensors/registry/config` spelling
to the read-only existing vendor config, and maps *only* the sensor registry
subtree to the seeded RAM directory. Each listener/consumer authenticates the real TMPFS seed once (a nonempty
version marker and at least one real nonempty flat registry file) under the
known /mnt TMPFS mount using openat2; it pins that root inode for its process
lifetime. Subsequent operations use duplicates of the pinned descriptor and
the original beneath/no-symlink/no-cross-device rules, not a mutable
version marker. Genuine DSP marker remove/recreate or rename is permitted
inside that exact RAM tree. A moved/replaced/missing pathname poisons the
registry authority permanently; the listener cannot bind to a new tree
or write through it. O_PATH metadata opens do not use incompatible
O_NONBLOCK. An initial missing/empty/symlink-polluted seed fails closed.
The read-only physical persist source is never a write destination. Direct
vendor DSP reads, original sensor config and specific existing SMEM board
sysfs attributes are read-only; no other filesystem paths, traversal, links
or cross-mount escapes are permitted in these wrappers. The upstream
`freopen` operation is intentionally rejected; firmware needs beyond the
observed path semantics are unproved. Existing stock `sensors` domain must
still authorize the permitted operations. Nothing bypasses SELinux.
Run `python3 test_sensor_paths.py` for independent live tmpfs/openat2 host
fixtures with synthetic local files. No phone/firmware execution is involved.

For a future approved integration, copy the reproducibly built listener
and private library into the opt-in Soong location (both public upstream
licensed). The .rc.in and file_contexts.in are **inactive templates**;
the former replaces the sole old vendor.sensors stanza, preserving its original
service UID/GID/capability and restricting launch to a single explicit gated
attempt, not creating a duplicate daemon. Neither auto-start nor dynamic
library interposition is enabled. Still required: matched Android OS
linker dependency verification, actual rebuilt vendor CHRE, reviewed narrowly
scoped native SDSP access policy, real registry seeding before the listener,
actual reverse callback/SSC enumerations, no new SELinux denials or
cold-start regressions. The F18 camera and existing audio paths are not touched.

### Second direct F18 capture confirms the two old listener service identities
The owner recorded two legacy sscrpcd processes with identical sensors labels,
UID/GID 1000 and group 3010. Their adsp_default_listener opens repeatedly
failed with ENOENT on domain 0. Read-only init inspection of the preserved
vendor image resolves the two definitions:
- vendor.sensors /vendor/bin/sscrpcd sensorspd in
  /vendor/etc/init/vendor.sensors.sscrpcd.rc:32 (early_hal)
- vendor.lowi /vendor/bin/sscrpcd in
  /vendor/etc/init/hw/init.sm8150.rc:600 (core, no sensorspd argument)
Do **not** remove the LOWI or ADSP services or change their provider. The
inactive template only changes vendor.sensors. Existing LOWI will not use
the new native provider because no global SDSP library or old path is
replaced. Our compile-time domain2 default is asserted; Qualcomm may
normalize that ID to a dynamic discovered logical SDSP instance. The actual
resolved device names and session zero are checked before any open, and
discovery itself considers only the exact SDSP names. Other PD attach/create
operations are denied. This is not a global domain override.
