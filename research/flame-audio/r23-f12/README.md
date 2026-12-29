# R23-F12

F12 lands three confirmed kernel fixes on top of R23-F11 (`b67ebfa` / `4007857`) with zero Android Framework changes, preserving all CS35L36 safety clamps (`-26.0 dB` PCM ceiling, `4500 mV` boost, `1600 mA` peak, VI protection guard) and SELinux Enforcing:

1. **ASM `VOL_CTRL` Unity Gain + Unmute (`q6asm.c`)**:
   - POPP topology `0x1000ffff` (`AUDPROC_OFFLOAD_EFFECTS`) contains `ASM_MODULE_ID_VOL_CTRL` (`0x00010bfe`).
   - Factory `Global_cal.acdb` only configures `0x00010c29` (`ASM_PARAM_ID_SOFT_VOL_STEPPING_PARAMETERS`), leaving `ASM_PARAM_ID_VOL_CTRL_MASTER_GAIN` (`0x00010bff`) and `ASM_PARAM_ID_VOL_CTRL_MUTE_CONFIG` (`0x00010c01`) unset.
   - Right after `q6asm_flame_set()` succeeds for normal playback (`ac->normal_media == p`), F12 sends a 76-byte in-band `FM_ASM_SET` (`0x0001320d`, V3 instance-ID format) setting `MASTER_GAIN = 0x2000` (0 dB unity, zero boost) and `MUTE_CONFIG = 0` (unmuted), verified through `flame_asm_sync()`.

2. **`ADM_RTAC_AUDVOL_CAL_TYPE` (Type 40) Support (`flame-media-cal-metadata.h`, `flame-audio-cal-uapi.c`, `flame-audio-cal-endpoint.c`, `flame-audio-owner.c`)**:
   - Stock SM8150 4.14 `audio_cal_utils.c` uses the identical 48-byte `struct audio_cal_type_audvol` layout for Type 40 as Type 12 (`FLAME_ADM_AUDVOL`).
   - F11 returned `-95` (`-EOPNOTSUPP`) 13 consecutive times on runtime `libvolumelistener.so` volume updates because `type=40` was omitted from `FLAME_CAL_SET` decode/dispatch despite `{ 40, 1, 8192 }` already being registered in `initial_types[]`.
   - F12 adds `FLAME_ADM_RTAC_AUDVOL = 40`, binds its 8192-byte slot (`media_buf[5]`), cleanly accepts `extent == 0` during live playback once the epoch's `(acdb, app)` absence proof holds, and logs exact `(extent, acdb, app, vol)` while returning `-EOPNOTSUPP` if any non-empty payload ever arrives.

3. **PCM DMA Visibility Barrier & One-Shot Non-Zero Sample Proof (`q6asm-dai.c`)**:
   - Adds `dma_wmb()` right after `copy_from_iter()` in `q6asm_dai_copy()` so Normal-NC playback ring writes (SMMU SID `0x1b21`) are globally visible to the DSP before `appl_ptr`/`ack` publishes the period.
   - Adds a one-shot per-stream non-zero sample check (`Flame F12 PCM non-zero samples verified ... peak=...`, or warning after 50 consecutive all-zero copies) to conclusively prove non-zero PCM payload delivery on-device.

## Host Verification

```bash
python3 research/flame-audio/r23-f12/test-f12.py
```

## Apply on ACK 6.18.39 F11 Tree

```bash
patch -p1 < research/flame-audio/r23-f12/f11-to-f12.patch
```

Rebuild `boot.img` / `2-ram.img` (paired with `R23-F6` vendor), boot on Pixel 4 (`flame`), and run `research/flame-audio/r23-f12/live/Read-F12.cmd`.
## Build & ABI Verification (2026-12-29)

- **Base**: ACK `3dd93d5f1d922d5aa97103f2322c46b724c62e17` + R23-F11 baseline (`f11.config`, `f11.ramdisk`, `f11.dtb`)
- **Toolchain**: `Debian clang version 19.1.7 (3~deb12u1)`, `Debian LLD 19.1.7`, `pahole v1.30`, `elfutils libdw 0.192` (zstd DWARF5)
- **Kernel Release / Vermagic**: `6.18.39-4k-g3dd93d5f1d92-dirty SMP preempt mod_unload modversions aarch64`
- **Ramdisk `.ko` CRC Check**: `420/420` matched (`0` missing, `0` mismatched across all 8 modules)
- **Host Unit Tests**: `python3 research/flame-audio/r23-f12/test-f12.py` (`-Wall -Wextra -Werror -fsanitize=undefined`) PASS

| Artifact | Size (bytes) | SHA-256 |
| --- | ---: | --- |
| `Image` | 54,368,768 | `e2ab8f323a998bdf928afe628f38cb76a7e6ed870e3c6f18a6b3efc5c5c2da3c` |
| `Image.gz` | 21,168,204 | `8df8fd12313e74cffe77364b2d373cc2cca633117966a0ec9c94a91d3feef047` |
| `kit/2-ram.img` | 24,260,608 | `c650b3df54bd9657c8dabf36dbe81f0bb54a8b29bf0a7271f24c531ee1994374` |
| `Flame-R23-F12-RAM.zip` | 24,535,620 | `f378152ddf0d5bc6958bb9d7e8862ad7ccb9d33bc70a863bfe025b43c9af0caf` |
| `f11-to-f12.patch` | 15,826 | `9f8936844bd45c59a4b25d4036b9637f95e46969fbb832bc34ed9f9ea4fcefb9` |

See `BUILD-EVIDENCE.json` for full provenance and verification fields.
## On-Device Live Test Record (2026-12-30, Pixel 4 `flame` slot b + R23-F6 vendor)

- **Boot & Safety**: Clean boot to Android desktop (`6.18.39-4k-g3dd93d5f1d92-dirty #4 SMP PREEMPT Tue Dec 29 20:46:40 UTC 2026`), SELinux Enforcing, CS35L36 dual-amp safety clamp active (`4.5V / -26dB / 0dB`), HAL postboot calibration (`type39 ret=0`, `CORE V3 Ready ret=0`) PASS.
- **Playback Chain Verification (4 consecutive generations, rx=513 & SAFE rx=514)**:
  - `Flame F12 ASM VOL_CTRL unity gain=0x2000 mute=0 ACK session=5`: PASS
  - `Flame normal ADM OOB MAP/PP/UNMAP ACK bytes=4164`: PASS
  - `Flame F10 PCM domain verified fe=4 sid=0x1b21 bytes=1920`: PASS
  - `Flame protected paired amp unmute readback PASS` & `Flame SAFE 514 right on left off dual VI readback PASS`: PASS
  - `Flame normal ASM RUN ACK` & `Flame normal PCM first-period WRITE_DONE bytes=960`: PASS
- **Root Cause Identified (All-Zero PCM From Userspace)**:
  - All 4 playbacks triggered `Flame F12 PCM WARNING: first 50 copies all-zero session=5 fmt=2 bytes=960`.
  - Corroborated independently by `dumpsys media.audio_flinger` (`AudioOut_D`, `Standby: no`, `Frames written: 699840`, `Master volume: 1.000000`, `Master mute: off`, **`Signal power history: (none)`**).
  - Secondary note: `type=40` (`ADM_RTAC_AUDVOL`) hit `phase=ledger-claim ret=-22` once because HAL never registered `type=40` via `op=200` at boot.
- **Next Step**: Inspect `AudioOut_D` active tracks, effect chains (`audio_effects`), and `MediaCodec`/`NuPlayer` logs to isolate why userspace/AudioFlinger feeds all-zero PCM into `audio_hw_primary`.
- **AudioFlinger Root-Cause Isolation (`dumpsys media.audio_flinger`)**:
  - Every ringtone track (`ST=2`, `Usg=6`, `session=505`, `AUDIO_DEVICE_OUT_SPEAKER_SAFE`) showed `L dB = 0`, `R dB = 0`, `VS dB = 0`, `PortMuted = false`, **but `PortVol dB = nan` and effective gain `G db = -inf`**.
  - Because `G db = -inf` (`0.0f`), `AudioMixer` multiplies all ringtone samples by zero before writing to `audio_hw_primary`, directly explaining both `Signal power history: (none)` and kernel `Flame F12 PCM WARNING: first 50 copies all-zero`.
  - Next target: inspect vendor `audio_policy_volumes.xml` / `default_volume_tables.xml` (`AUDIO_DEVICE_OUT_SPEAKER_SAFE` / `STREAM_RING` curve) and `AudioPolicyManager` (`setMinVolumeIndexForGroup: Invalid group id -1`).
- **Confirmed Vendor Root Cause & Live Verification (`audio_policy_volumes.xml`)**:
  - `logcat` (`AS.AudioService`) looped every 2s with `onVolumeRangeInitRequestFromNative: Failed to init min/max for volume group -1 for stream 11` (`AUDIO_STREAM_ASSISTANT`) -> `initStreamVolume failed with 1 will retry`.
  - Root cause: `R23-F6` `/vendor/etc/audio_policy_volumes.xml` (derived from Pixel 4 stock Android 13) omits `AUDIO_STREAM_ASSISTANT` (`stream 11`), blocking `AudioService` from initializing `Index Min/Max` for **all** volume groups (all stuck at `-1 / -1` -> `PortVol dB = nan` -> `-inf dB` silence).
  - Live bind-mount of `/vendor/etc/audio_policy_volumes.xml` with `vendor-audio_policy_volumes-assistant.xml` appended + userspace restart (`stop; start`) verified:
    - `AUDIO_STREAM_ASSISTANT (id: 3)` mapped to `AUDIO_STREAM_ASSISTANT(11)`
    - `AUDIO_STREAM_MUSIC (id: 6)`: `Index Min = 00`, `Index Max = 25`, `0002 : 10`
    - `AUDIO_STREAM_RING (id: 10)`: `Index Min = 00`, `Index Max = 07`, `0002 : 05`
    - `AudioFlinger` track `PortVol dB` recovered from `nan` to `-12`.
  - **Deployment requirement**: Live `stop; start` soft-reboot leaves `vendor.audio-hal` (`audio_hw_primary`) in `-EAGAIN` (`out_standby_locked_by_stream`) because HAL postboot calibration does not re-run cleanly across soft userspace restarts. Bake `vendor-audio_policy_volumes-assistant.xml` directly into `/vendor/etc/audio_policy_volumes.xml` (in `R23-F7` vendor image or vendor overlay) and perform a normal cold boot (`fastboot boot 2-ram.img`).
