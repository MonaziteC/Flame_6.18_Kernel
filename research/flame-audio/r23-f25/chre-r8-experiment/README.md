# Flame R8 independent native CHRE candidate (offline; cross-review required)

## Goal and boundary

The R7 hardware run has genuine six-class ordinary sensor readings, derived
fusion/uncalibrated inventory, and a working native SLPI sensor registry.
Keep that successful SSC provider and listener byte-for-byte. This candidate
repairs the additional stock Android CHRE context-hub transport, not a
replacement sensor or an app workaround. No Android framework, global
libsdsprpc, extra remoteproc, calibration/persist, or kernel changes.

Elmyra initializes an actual ContextHubClient from hub 0; an empty hub list
currently causes its crash. The original MAX11261 grip ADC is not a substitute
for the real Elmyra nanoapp. Factory Elmyra ID 0x476f6f676c00100e v3 and Oslo ID
0x476f6f676c001014 v5 are preloaded by the existing vendor daemon/manifest.
These DSP files remain untouched and are not included. The
[Coral 6.17 notes](https://github.com/HemangKumawat/omarchy-mobile/blob/coral-bringup-docs/device/coral/NOTES.md)
prove actual raw SSC sensor traffic, not the Android Context Hub or gesture
recognition. Oslo additionally requires a genuine SoundTrigger module;
this candidate alone cannot claim to repair Oslo.

## Changes from the separately researched R7 candidate

- The stock chre_daemon_msm service has user context_hub, primary group
  wakelock (3010), supplemental context_hub (1080). Exact original identity
  validated, not incorrectly requiring primary gid 1080. Keep original
  group/capabilities/socket. In ueventd change only the native nonsecure
  SDSP mode from 0400 system:system to 0440 system:context_hub
  (owner remains system). Update the successful R7 gate's expected DAC
  line correspondingly; no changes to QMI, timers, SUIDs, or HAL fallback.
- Start the stock daemon exactly once via an asynchronous init trigger after
  the successful R7 finish selector and real native listener, with the
  opt-in registry prerequisites. Native entry independently rechecks actual
  listener service state and exact real SUID snapshot through all startup
  operations. No blocking exec, global wait, restart, or fake readiness.
- Open only /dev/fastrpc-sdsp with O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW;
  validate precise uid/gid/mode, SELinux type, and same device/inode/rdev before
  and after actual open. No secure-node probe/fallback. Kernel ACK 6.18
  already has CB1/CB2/CB3 and allocates distinct free sessions/client_id;
  device release invokes release for its own client_id. No evidence yet that
  second native attachment on this physical firmware succeeds.
- Preserve AP bootstrap order and original three legacy remote_handle ABI
  calls. Source authority:
  [daemon](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/msm/daemon/fastrpc_daemon.cc#L48-L79),
  [generated stub](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/msm/daemon/generated/chre_slpi_stub.c#L495-L563).
  Native static selection is not attach; only actual transport return codes
  are used. Startup selection/attach/time sync/monitor/start is bounded 12s.
  Each subsequent synchronous method-5 send (including preload and HubInfo)
  and stop/close is bounded 6s; no timeout on intentional idle blocking
  RX/WAIT. This does not prove whole daemon preload or framework timing.
  Source LPMA init starts an asynchronous worker; SoundTrigger remains
  a separate blocker for LPMA-dependent functions.
- Reverse SDK file operations restricted to read-only factory DSP/RFSA roots,
  descriptor-based openat2 with BENEATH, NO_SYMLINKS, NO_XDEV; no registry,
  config, sysfs or private-data IO. Actual factory DSP skeleton's five ELF
  dependencies are in /vendor/dsp/sdsp, with dlopenbuf use present. Preserve
  ID19 ordinary absolute paths only within guarded roots; true ID31 directory
  metadata for exact DSP and RFSA roots; correct native ID34/36 fd path
  (absolute guarding, relative domain-path success result, full bounded
  read including EINTR, max 16MiB, real DMA mapping and unmap/free on error).
  Stock firmware use of ID34/36 is a candidate compatibility gap from native
  code and ELF evidence, not a captured first-boot method trace.
- New independent libflmchre.so; stock daemon sole DT_NEEDED name replaced
  at equal length. The property/DAC/policy delta never affects other FastRPC
  clients, and existing SSC library remains sole owner of RAM registry.
- Policy delta intentionally adds precisely scoped read/ioctl (5 SDSP
  xperms), system DMA heap allocation (0x4800), and read-only 3 status
  types. Real ext4 xattrs adsprpcd_file (factory DSP), vendor_file (RFSA),
  vendor_configs_file (preload manifest) already support required reads.
  vendor_default_prop read for init.svc.vendor.sensors already allowed.
  No registry write, status set, generic device or broad file grants.
  Strict baseline itself fails 14 historical assertions / 19 concrete rule
  pairs; candidate produces exactly the same, not a strict-clean build.
  Scratch AV policy never installed.

## Reproduce / review

1. Use exact successful R6 generated inputs (recorded in build.py; SHA locked),
   pinned Qualcomm commit 84e3eff90ab902b39ec07eb1b4a87d796b507fcc, official
   Android NDK r28c.
   `python3 build.py --r6-src <exact-source-dir> --upstream <local-checkout> --ndk <ndk> --out <new-dir>`
2. Run `gate/build.sh` from gate/ with ANDROID_NDK_HOME set to r28c. This
   gate differs from the already successful R7 gate source by one DAC
   predicate; `python3 gate/verify.py` runs 21 actual wire/timeout fixtures.
3. Run `test_reverse.py <new-dir>/src <local-checkout>` (actual generated
   ID34/36 with mock DMA), `test_paths.py <new-dir>/src` (actual Linux openat2),
   and build test_boundary.c as a host fixture using upstream inc/,
   fixture_inc/ and this directory in include paths, with -pthread.
4. Read original stock daemon/init/ueventd/vendor policy from the authorized
   exact R5/R6 vendor image; no full proprietary files published. Stage with
   `stage_review.py --base <four exact extracted files> --r7-reviewed <R7 reviewed ELF dir> --out <new-stage> --provider <new-dir>/libflmchre.so --gate gate/flame_ssc_gate`.
   This checks old SHA, new provider/gate SHA and emits only six candidate
   files. Run audit_abi.py with NDK, provider, rebound daemon, actual vendor
   library tree. Existing R7 files except the gate must remain byte-identical.
5. Review strict/effective policy with verify_policy.py using actual exact
   Android17 split CIL bundle, secilc/libsepol v35 and old vendor CIL. This
   never loads device policy or builds a deployable precompiled policy.

Do not publish the OEM daemon, rebinding output, firmware, raw image, private
split policies, logs or local compiled ELF. See source.sha256 and
REVIEW-MANIFEST.json for the source-only text range and exact local stage
hashes. Do not integrate until independent source/policy/ext4 metadata review.

Future actual validation: preserve all R7 ordinary physical sensor data,
Enforcing and protected persist, verify CHRE init starts and second attach
real success, real ContextHub HubInfo and the stock nanoapp IDs loaded,
and measure physical grip recognition. Log CHRE native stage/RPC errors,
listener state, HAL/daemon boot times and AVC. No fabricated hub or event.
