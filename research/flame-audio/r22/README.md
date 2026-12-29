# Flame Linux 6.18 R22 -> R22f Protected Audio, ION, Q6Core & ADM Fixes

Unified delta on top of the exact R21-CalFix integrated ACK (`android17-6.18` `3dd93d5f1d922d5aa97103f2322c46b724c62e17`) source tree. Contains source patches, SHA-256 manifests, host UBSan unit tests, build evidence, and Windows observer scripts only (no private logs, calibration payloads/values, vendor binaries, or boot images).

## Summary of Changes (`r21-calfix-to-r22f.patch`, 15 files)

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
4. **R22d / R22e — Cirrus `GET_TEMP` Variable `param_size`, Clean Relink & Exact `boot_id` (`sound/soc/qcom/qdsp6/flame-vi-report.c`, `q6afe.c`)**:
   - **Real-hardware verified on R22e (`boot-id=53b111cc-09ba-44f9-86e9-10f835a80db6`)**: **21/22 evidence gates PASS**, including `Stock_VI_report_matches=1`, `Driver_combined_health_verified=1`, `Real_normal_RX_BE_borrow=1`, `Paired_amp_unmute_actual_readback=1`, and `Normal_ASM_actual_ACK=1` (`Flame normal ASM OPEN/FORMAT/PP ACK fe=4 session=5 app=69936`).
   - Fixed `boot_img_hdr_v2.id` SHA-1 computation (exact 5-argument `mkbootimg` v2 digest including 4-byte `recovery_dtbo_size=0`) and clean `vmlinux` relink.
5. **R22f — ADM `ADM_CMDRSP_DEVICE_OPEN_V5` `open.reserved` Padding & Wire Diagnostics (`sound/soc/qcom/qdsp6/q6adm.c`, `q6routing.c`)**:
   - R22e real-hardware log proved `Normal_ADM_actual_ACK=0` was the sole remaining blocker (`Flame normal PCM prepare fe=4 stage=adm_route ret=-71`).
   - Root cause: `q6adm_callback()` rejected `ADM_CMDRSP_DEVICE_OPEN_V5` with `-EPROTO` (`-71`) when `(adm->pending_strict && open.reserved)` was non-zero (SM8150 ADSP does not guarantee zeroed upper 16-bit padding in `adm_cmd_rsp_device_open_v5_t`; neither upstream Linux nor Google stock Pixel 4 `q6adm.c` checks `open.reserved`) or if dedicated `OPEN_V5` uses OEM `EVENT` (`0x0081`) framing.
   - Fix: stop rejecting non-zero `open.reserved` padding while still rejecting `INVALID_COPP_ID` (`0xff`) and `0xffff`; accept OEM `0x0081` alongside `0x0181` on dedicated `ADM_CMDRSP_DEVICE_OPEN_V5` (exact 40B packet / 8B payload); add safe non-secret per-stage ADM route and wire failure diagnostics in `q6adm.c`, `q6routing.c`, and `Test-AudioNormal-R21.ps1`.

## Verification

- Apply & check: `./apply.sh /path/to/r21-calfix-ack-tree`
- Host UBSan suite: `./tests/run.sh /path/to/r22f-ack-tree`
  - `test-r22-audio-fixes.py`: 46 cases PASS
  - `test-flame-vi-report.py`: 42 cases PASS
  - `test-q6core-legacy-isolation.py`: 5 cases PASS
  - `test-q6adm-callback.py`: 312 cases PASS
  - `../r19/tests/test-oem-afe-asm.py`: 327,799 extracted production cases PASS
- ARM64 build (`6.18.39-4k-g3dd93d5f1d92-dirty`, Ubuntu clang 18.1.3 + LLD + pahole v1.30):
  - `DTB` SHA-256: `10c423ad1c7b4dbc5514f47d095e3f46168cb394f54bf87a8429542b544153af`
  - `IKCFG` SHA-256: `b015b3488d75c88696cda32b3097a074429264b52fc63c6dd67861ecce1c15db`
  - Ramdisk 8 `.ko` ABI CRCs: 420/420 match (`missing=0, mismatches=0`)
  - R22f clean relink + exact `mkbootimg` v2 `boot_id` (`id_match=True`) `2-ram.img` (`Image.gz`, 24,264,704 bytes) SHA-256: `e0d8fbdd2ea95861247764235b37ec7f825da1f1f574674fd83443684f0fb512`
  - QEMU ARM64 smoke test (`probe/smoke.sh`): PASS through `FLAME-PROBE PID1_READY` -> `flamelog.ko` -> `boot_watch.ko` -> `mount-android` -> `exec /system/bin/init selinux_setup` (`V18 CI FIRMWARE FSTAB OK`).
- Real-hardware status: R22e verified 21/22 gates including paired amp unmute and normal ASM ACK; R22f ADM ACK and physical speaker sound remain pending user listening test on device.
