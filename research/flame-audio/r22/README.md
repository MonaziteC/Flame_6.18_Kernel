# Flame Linux 6.18 R22 -> R22d Protected Audio, ION & Q6Core Fixes

Unified delta on top of the exact R21-CalFix integrated ACK (`android17-6.18` `3dd93d5f1d922d5aa97103f2322c46b724c62e17`) source tree. Contains source patches, SHA-256 manifests, host UBSan unit tests, build evidence, and Windows observer scripts only (no private logs, calibration payloads/values, vendor binaries, or boot images).

## Summary of Changes (`r21-calfix-to-r22d.patch`, 13 files)

1. **R22 — Protected Audio Lifecycle, UAPI & Cirrus Source Fixes**:
   - `sound/soc/qcom/qdsp6/flame-audio-cal-uapi.{h,c}`, `flame-audio-cal-endpoint.c`: accept non-DMA 248-byte `FLAME_AFE_HW_DELAY_CAL_TYPE` (`type=21`) as a validated no-op while preserving strict DMA/non-DMA type separation.
   - `sound/soc/qcom/qdsp6/flame-audio-owner.c`, `sound/soc/qcom/flame-machine-binder.c`, `flame-vi-machine.c`: allow clean pre-FE standby retirement and pre-unmute recovery so normal HAL startup/retry cannot latch `-116` (`-ESTALE`); fix `set_common` verification ordering and add rate-limited non-secret error markers.
   - `sound/soc/qcom/qdsp6/flame-cirrus-persist-source.c`: fix cross-thread credential verification while keeping fail-closed per-unit original source authorization intact.
   - `sound/soc/qcom/qdsp6/flame-cirrus-config.c`, `q6afe.c`: add bounded Cirrus stock health settle polling (`24 x 25 ms = 600 ms`) for `-EAGAIN` and non-secret stage diagnostics.
2. **R22b — Android Codec2 / MediaPlayer / SoundPool ION Compatibility (`drivers/misc/flame_security/flame-ion.c`)**:
   - Real-hardware verified fix eliminating `E/ion (-EOPNOTSUPP)` -> `MediaCodec NO_MEMORY` -> `MediaPlayer Error (1,-12)` / `AudioTrack status: -9 output 0`.
   - Routes `BIT(25)`-containing wildcard heap masks (e.g. Codec2 default `~0U`) and legacy `BIT(0)` to the SELinux-checked DMA-BUF `system` heap, and permits `ION_FLAG_CACHED_NEEDS_SYNC` while rejecting secure/unknown flags and keeping QSEE pools (`BIT(19)`/`BIT(27)`) and `flame_request_ok()` unchanged.
3. **R22c — Early-Boot `AVCS READY query ret=-5` Isolation (`sound/soc/qcom/qdsp6/q6core.c`, `q6asm-dai.c`)**:
   - Real-hardware verified fix isolating `core->legacy_faulted` to zero-token legacy queries (`if ((!token && core->legacy_faulted) || core->legacy_pending)`), preventing an early-boot ADSP timeout from poisoning unique-token (`BIT(30)|seq`) `AVCS READY` queries (`Flame AVCS READY query ret=0 state=0x1`, `CORE V3 Ready ret=0`).
   - Added non-secret per-stage diagnostics in `q6asm-dai.c` and `Test-AudioNormal-R21.ps1`.
4. **R22d — Cirrus `GET_TEMP` Variable `param_size` (`sound/soc/qcom/qdsp6/flame-vi-report.c`, `q6afe.c`)**:
   - R22c real-hardware `dmesg` proved the full path succeeded through `AVCS READY`, `CORE V3 Ready`, `MediaCodec/ION`, `clean standby`, `AFE RX/TX` topology/group `START ACK`, and `Flame normal Cirrus paired config/usecase ACK`, failing only at `Flame normal Cirrus stock health failed ret=-71 tries=1`.
   - Root cause: Pixel 4 ADSP firmware (`b0025414`, see `../r19/OEM-AFE-ASM-wire-proof.md`) sets `param_hdr.param_size` to the actual CSPL tuning struct size (384 bytes is `CRUS_PARAM_TEMP_MAX_LENGTH`, with remaining bytes zeroed), whereas `vi_param_response()` previously required `param_size == 384`.
   - Fix: `flame_cirrus_vi_decode_v2()` accepts 4-byte-aligned `param_size` in `[64, 384]` (covering `d[0..15]`) with strict zero verification of trailing bytes; `flame_afe_vi_tx_timing_decode()` remains exact 24 bytes; `q6afe.c` adds non-secret header diagnostics on non-`-EAGAIN` failures.

## Verification

- Apply & check: `./apply.sh /path/to/r21-calfix-ack-tree`
- Host UBSan suite: `./tests/run.sh /path/to/r22d-ack-tree`
  - `test-r22-audio-fixes.py`: 46 cases PASS
  - `test-flame-vi-report.py`: 42 cases PASS
  - `test-q6core-legacy-isolation.py`: 5 cases PASS
  - `../r19/tests/test-oem-afe-asm.py`: 327,799 extracted production cases PASS
- ARM64 build (`6.18.39-4k-g3dd93d5f1d92-dirty`, Ubuntu clang 18.1.3 + LLD + pahole v1.30):
  - `DTB` SHA-256: `10c423ad1c7b4dbc5514f47d095e3f46168cb394f54bf87a8429542b544153af`
  - `IKCFG` SHA-256: `b015b3488d75c88696cda32b3097a074429264b52fc63c6dd67861ecce1c15db`
  - Ramdisk 8 `.ko` ABI CRCs: 420/420 match (`missing=0, mismatches=0`)
  - R22e clean relink + exact `mkbootimg` v2 `boot_id` (`id_match=True`) `2-ram.img` (`Image.gz`, 24,260,608 bytes) SHA-256: `6103d78c33cfc6c8592fc28d438049eff62d4a753de605f452b0df61d5d7cc29`
  - QEMU ARM64 smoke test (`probe/smoke.sh`): PASS through `FLAME-PROBE PID1_READY` -> `flamelog.ko` -> `boot_watch.ko` -> `mount-android` -> `exec /system/bin/init selinux_setup` (`V18 CI FIRMWARE FSTAB OK`).
- Real-hardware status: R22c verified through `Cirrus paired config/usecase ACK`; R22d physical speaker audio output remains pending user listening test on device.
