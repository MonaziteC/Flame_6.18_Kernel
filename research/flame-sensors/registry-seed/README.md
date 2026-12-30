# Flame-only factory sensor registry seed (source review, OFF)
Scope: Pixel 4 Android 17 on F18 kernel / F15 vendor. This is not a phone
package and does not claim that the Android sensor list or Motion Sense works.

## Evidence
- Donor HemangKumawat/omarchy-mobile-coral: userspace/services/sensor-runtime.sh
  copies a device's own persist/sensors/registry/registry and sns_reg_version
  from RO persist to RAM for its own hexagonrpc service. Linux desktop services,
  device-specific calibration/firmware and Coral sensor JSON are NOT included.
- Flame ref 5ac452de840d99071f6f6ec6a3a50bb41d8b4a7c: engineering handoff disables
  stock fstab.persist and mounts /mnt on tmpfs; it is not modified here. F15
  starts SLPI in post-fs-data. Its audio-GPT route only binds /audio. Stock
  vendor init expects /mnt/vendor/persist/sensors/registry/registry and
  vendor/etc/sensors/hals.conf loads sensors.ssc.so. These are independent.
- Genuine F15 raw SHA-256
  a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d.
  Confirmed by private, non-persistent COW replay: F6 ab5a7da5… -> F7
  2851d1cf… (two exact public script ranges) -> F15 (three exact ranges).
  No vendor content is distributed. f2_lsm6dsr / f2_bmp380 configs, sdsp
  CHRE skeleton, sensors.qti, sscrpcd sensorspd, CHRE daemon and SSC HAL
  configuration are present, not hardware function proofs. Existing legacy
  libsdsprpc.so names /dev/sdsprpc-smd; do not alias the upstream node.
- Android reference: https://android.googlesource.com/platform/system/core/+/refs/heads/main/rootdir/init.rc
  queues post-fs before late-fs/early_hal and post-fs-data. The exact installed
  PixelOS image's init.rc was not available, so actual scheduling, namespace
  propagation, labels and on-device property import are not verified.

## What the candidate does
Only a deliberately paired **RAM** image with androidboot.flame_sensor_registry=1
and a future explicitly prepared vendor would engage the new RC action.
Neither boot cmdline nor any image is changed in this delivery. The setting
does not persist across a different RAM boot. The hook checks the Flame vendor
property too. Do not enable it until exact platform init and policy are verified.
The normal F15 image and init flow remain untouched.

Before any mkdir, chown, relabel or mount in this hook, a bounded, read-only
guard checks Enforcing, same-phone GPT by-name/uevent/block ro=1, mount
inventory, trusted RAM parent paths, stage ownership/modes and existing source.
Only exact, per-boot enum selectors (/mnt or /dev/null) are allowed. Refusal or
timeout leaves the target selectors disarmed; commands directed below
/dev/null cannot create paths or mount there. No wait_for_prop, HAL wait, or
remoteproc control occurs. Source is the same canonical RO/noload mount as
existing F15 audio. Duplicate source, second partition mount apart from the
existing protected /audio bind, nested sensor/source mounts, or unexpected
owners/modes are rejected. Guard and seed use time-limited exec_start rather
than entering a wait for another init event. A single correctly mounted source
is reused and its metadata is not changed. Init needs no new raw block grants.

The helper reads exactly sensors/registry/{registry/<regular files>,sns_reg_version}
from the validated source; kernel-enforced no symlinks/no filesystem crossings,
no device nodes/hardlinks, owner/type/mode allowlisting and size/count limits.
Data are copied only to the existing /mnt tmpfs. Targets must receive the
stock sensors_persist_file label, and original acceptable UID/GID/mode are kept.
Each copy is byte-compared with its original before a single RENAME_NOREPLACE
makes the complete RAM registry visible at the canonical vendor path. No
private calibration bytes or filenames are logged. Preexisting destinations,
including empty ones, are never replaced. A failure/timeout can leave private
root-only, bounded temporary staging bytes until reboot, but never publishes a
partial registry or edits the physical persist. No sensor/CHRE services are
restarted, no system/SELinux enforcement/handoff/ADSP changes are made.

## Host and cross checks
Linux with openat2/renameat2; set NDK_CC to an actual Android NDK arm64 clang.
Run bash verify.sh. Local verification used NDK r28c / AArch64 API 35, -Werror,
20 fresh synthetic data cases, 19 mount inventory cases, including write/read
isolation, malformed source, duplicate mounts, collision and bounded input.
These are not hardware tests.
The strict PixelOS/F15 CIL baseline and candidate each exit 255 with the same
14 inherited neverallow diagnostics, byte-identical full log SHA256
86417804a0ac37a5d7b05a4a0a856f9ad6ccc20ab8582b6945182b34ab3d7fa4.
No check was disabled; no compiled policy was produced or included. This is a
blocked shipping gate, not a PASS. No device code was run and no partition was
flashed. The package contains source only; never replace the live policy or
release an image from this snapshot.

## Next acceptance, not confirmed by this artifact
Check the exact PixelOS init stage order, earlier sensor activation and boot
property/namespace, source/target label expansions, GPIO/device/stock HAL ABI
and an uncompromised strict policy before packaging. On a compatible opt-in
boot verify one safe mount, a complete staged registry (metadata only), normal
ordinary Android sensor list and changing stationary/moving event samples.
A running SLPI, service registration or an enum list alone is not a pass.
CHRE nanoapp communication and radar are separate acceptance gates.
