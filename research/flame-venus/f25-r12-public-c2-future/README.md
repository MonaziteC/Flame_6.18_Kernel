# Flame public Android Codec2: separate future cold-boot candidate

**Not R12. Do not install any rc, manifest, executable, property context,
module, or policy from this folder.** Evidence lock false in independent TU.
No public success asserted. R11 native proof was real 24 H264 frames,
320x192/8fps, content/PTS/EOS and actual firmware END; R11 local C2 actual
component creation/queue and second END returned zero frames. Corrected
R12 local must produce actual mapped 24 frames/26 works/CSD/PTS/EOS/END first.
No encoder/HEVC/GCam claim.

## Why separate cold boot

Exact PixelOS seventeen frameworks/av client process-statically caches
declared services and call_once traits. Declared unavailable HIDL can block
getService indefinitely. Early empty trait result cannot be promoted later
without framework restart. Android17 C2ComponentStore contract
listComponents <=500ms, createComponent/createInterface <=100ms: never wait
for hardware on Binder listing. Previous staging-disabled rc and old service
returning before registration are prohibited with new declared VINTF. Current
R11/R12 do NOT declare this instance.

## Three phases

**1. Strict early timing proof before activation.** Actual R11 late manual
GREADY (~173s in earlier run) proved no cold-enumeration safety. Prior direct
DT okay freezes desktop. Actual R11 vendor init starts SSC gate post-fs-data,
existing Qualcomm C2 service class hal. Earliest all four RP/SSC ready and
first MediaCodec discovery relative to that lifecycle are NOT established:
cold printk ring rolled. Independent observe_boot.cpp only records BOOTTIME
state transitions of four actual RPs, existing sensor latch/SUID,
qti/allocator/media service and boot_completed. No module/property writes,
video opens or sensor requests. Optional observe-boot.rc is a separate
passive source candidate, without new VINTF. Capture actual existing
Codec2Client/MediaCodecList first discovery logs and time-to-desktop on the
same boot. If no reliable lead of verified prerequisites over class-hal and
first discovery, do not activate public source. Observation alone is not
authorization to enumerate earlier.

**2. Asynchronous one-shot boot gate.** New distinct vendor cold candidate
only, accepted native AND local output evidence plus exact new kernel/module
and firmware SHA pins. Monitor boot_guard.cpp runs as system, read-only
sysfs/props/files, no CAP_SYS_MODULE, no direct module loader, no shell
command, no physical persist. Existing init vendor_modprobe domain runs
three explicitly named disabled oneshot module services on gated property
stages. Do NOT change original init.insmod.sh, original module-ready latches,
or block init with wait_for_prop or exec_start. Monitor starts post-fs,
checks exact Flame boot/B/Enforcing, initially direct-disabled DT, no prior
gate/core/decoder/encoder, four actual running RPs and real SSC listener/
ready/SUID, no recovery. It requires actual GREADY, strict DMA/exclusive
group and reserved low/high, physical unbound aa00000; then actual matched
bound HFI profile456, then real decoder access parameter Y and one unique
physical decoder sysfs path/char81. Existing gate returns0 even GFAIL_STOP:
future kernel patch 0001-gate-result-readonly.patch is REQUIRED, get-only
param result records actual GREADY/GFAIL branch, release-store/acquire,
setter NULL, cannot spoof at insmod or runtime. Any failure/timeout/change
means terminal failed, no retry, reset, rmmod or rebind. Absolute BOOTTIME
25s monitor deadline includes hashing. Init timeout_period30 kills only
read-only observer if stuck, NEVER modprobe/kernel actors. Consumer_closed
checked before every next stage and init trigger; already-authorized actor
may finish late but no further staged request/trait, never kill/unload a
possibly live firmware actor. Early hardware safety remains unproven.

**3. Short pre-registration decision and immutable store.** Independent
noncritical class hal service starts regardless of gate status (not
disabled/oneshot). Its main awaits <=1.5s absolute BOOTTIME decision after
normal minijail/rpc setup, expects guard ready BEFORE service start, not
artificial 30s framework stall. Sole query worker checks trusted boot-scoped
ready:videoN, exact release/board/B, mediacodec euid1046, actual ordinary
V4L2Device query/caps and one exact interface/trait. No unrelated camera
opened. Monitor resolves physical sysfs parent and runtime checks no
symlink, char81, QUERYCAP. Query-only worker may block; main never joins
past deadline, seals result and ignores late reply. Before register set and
read back one-way consumer_closed=1. Only consumer property writable by
ordinary trusted mediacodec; it cannot authorize stages/publish ready.
Missing/failed guard, timeout, incorrect permission/caps or seal failure
register immutable empty ComponentStore with FAILED result; NOT successful
activation or fake traits, no late insertion. HIDL listComponents simply
returns already chosen trait list, no hardware readiness wait. Logs startup,
registration ready/empty+reason and first actual HIDL trait query BOOTTIME.
On service crash/restart same boot closed1 → immediate empty failed store,
no gate reload or re-advertisement. Existing framework cache may retain
stale prior trait, create returns NOT_FOUND; no framework restart. No
automatic retry; next explicitly authorized cold boot required.
1.5s bounds DECISION only, not linker/minijail/binder registration time.
Without verified actual service dependencies and cold dispatch/timing,
a declared missing/crashed service can still block framework. Release
requires exact startup/registration measurements and first discovery proof.
Keep original A and matched B/vendor/RAM rollback.

## Required release/AV gates (not granted)

- Stock default QTI/Dolby/AAC services unchanged. Actual current vendor
  default C2 manifest remains; only unique @1.0::IComponentStore/flame_venus
  in future fragment and unused pre-labeled mediacodec_exec candidate
  path, verify absent/in-place label before install. No dynamic VINTF.
- Exact existing vendor_modprobe domain from netmgrd RC, exact new module
  paths and dependency file/CRC/signature. Existing vendor_kernel_modules
  labeling and effective AV must be independently verified. No new broad
  cap, sys_admin or arbitrary loader to ordinary codec.
- Ordinary codec UID1046+camera gid1006, initial userns/euid/fsuid and
  existing strict video_device DAC/SELinux; explicit kernel opt-in
  flame_android_c2=1 only this future authorized cold test. No idle PM
  opt-in until independently physically verified.
- Dedicated monitor/observer domain limited read exact physical sysfs,
  existing sensor props and pinned RO files. Separate exact control prop
  type for stage/decision, monitor-only set and vendor_init/mediacodec
  read, separate consumer_closed prop initially0 by vendor_init and
  mediacodec set1/monitor read. No broad sysfs/dmesg/prop grant, no
  capability/sys_module for monitor/service, no persist. A2/A5 actual
  split-policy strict context/effective AV/neverallow and DAC required.
- Exact existing ARM64 minijail policy and target API17 ABI+vendor
  namespace/dependency audit, no RPATH/stubs/fake services. Missing policy
  or wrapper/link/register failure itself can block declared service:
  installation withheld until startup evidence. Keep public header distinct
  from local R12; full dependent TU rebuild required in future.

## Actual capability/normal Android app proof matrix

Source evidence blank and false, no active codec XML. After actual corrected
local C2 pass, generate dedicated low-priority public decoder description
only for real tested constrained-baseline H264 320x192/8fps. Full bitrate
or Level3 envelope NOT proved by one short fixture. XML size/rate/profile
and max concurrent1 must reflect verified limits; check actual MediaCodecList
REGULAR_CODECS reported values, aliases and no accidental broad defaults.
Unknown limits remain unproven; do not advertise HEVC/encoder/secure,
software fallback, or change GCam/defaults. Ordinary createInterface and
createComponent 100ms still needs actual timings and possibly immutable
cached caps instead of repeated query-only I/O.

* Normal Android APK, ordinary app UID (not root/app_process/su), exact
  canonical c2.flame.venus.avc.decoder explicit createByCodecName, query
  REGULAR list actual nonsoftware hardware decoder MIME and exact capability.
  Existing A1 independent Java fixture source to retarget as ordinary APK
  after public candidate accepted. Original fixture SHA
  57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd.
* Standard separate csd-0 SPS and csd-1 PPS, first AU excludes duplicated
  SPS/PPS (retain original AUD/SEI/IDR, actual HAL first merged bytes exact).
  Public decoder must support multiple consecutive CSD works, retain each
  until paired genuine first consumption; local R12 one-CSD branch is not
  full public API. First-four prequeue local fixture only, generic short
  non-EOS input needs bounded startup latency. Test separate and in-band
  identical headers, one/short/full AU count, invalid/late/duplicate CSD,
  true fail-stop on malformed/fence/error/timeout/flush and cleanup.
* Real 24 output Image YUV_420_888, actual crop/row/pixel strides and
  plane bounds, actual Y/U/V golden sample means, exact PTS order, no
  duplicate/extra frame, true EOS. Explicit stop/release, same boot,
  Enforcing, independently unique actual kernel END after session,
  no kernel/SLPI/SMMU fault, stable original audio/display/camera. No
  saved pixels or user media. Local ComponentStore proof not public proof.
* Expand one physical capability at a time: generate deterministic original
  synthetic moving color quadrants and pinned Annex-B AU/expected Y/U/V/PTS
  manifest. Proposed H264 constrained-baseline 720p 1280x720 and 1080p
  1920x1080 at both8fps/30fps, verify actual SPS/profile/level and
  controlled bitrates with encoder metadata and CPU oracle. Native
  24 true contents/PTS/END first, then local, then ordinary public.
  Repeat different durations/bitrates and repeated sessions, measured
  latency/crop/stride/teardown. Do not infer full Level3.1/4 throughput
  or arbitrary rates from one clip; Main/High/B-frames only after genuine
  independent support. HEVC requires separate actual HFI mask/profile/
  format/DPB/teardown and native proof first (8bit Main then Main10),
  no capability based solely on firmware mask. No encoder/secure claims.
  Production priority unchanged until actual public regressions passed.

## Validation and handoff

Host actual pure ColdBootState9 ASan/UBSan lanes, including success,
timeout, prior module, GFAIL, lack strict group, lost prereqs, changed
boot, encoder and absent access with late reply; no real hardware claim.
Streaming SHA25614 boundary lengths compared with independent hashlib.
Actual Android ARM64 Werror TUs compiled with prior exact Clang21/API37
platform libc++ closure: PublicEvidenceLock, FlameVenusVerified-public,
boot_guard, PublicService, observe_boot. Evidence false in separate TU
rather than fold away all real paths. No full service link, kernel build,
on-device registration or hardware. Kernel status patch dry-apply exact.
Existing prior upstream source needed; copy these candidate sources only
into a separate build; prepend public include root to existing exact
platform include flags (not local gate header), link existing reviewed
HIDL1.0 and libchrome source implementation only for future public service.
AOSP Android17 init timeout_period documentation verified; do not extend
that timeout to module worker processes. Source whitelist SOURCE-SHA256SUMS.
