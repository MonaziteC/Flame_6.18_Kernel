# Flame V29r8 Audio R12 — AVCS owner/readiness isolation

This experimental patch is applied after the exact R11 research replay (`aedac3ef`, ACK `3dd93d5f1d922d5aa97103f2322c46b724c62e17`, original R7 integrated source `f7f9f18523a444ef4ed05e1c8a1558a545f09ad7`). It is **not an audio restoration or release**. It is deliberately not wired into default CI.

## Findings and implementation

* R11 reported MAP (`0x12924`) completion shortly before a hardware reset; no REGISTER completion was recorded. This is not sufficient evidence of the exact faulting instruction, IOVA range, or SMMU configuration.
* Public [original q6core](https://android.googlesource.com/kernel/msm-extra/+/0b448b2dd6284dd8817dd76eb25dfbf2dff64853/dsp/q6core.c), [audio calibration](https://android.googlesource.com/kernel/msm-extra/+/0b448b2dd6284dd8817dd76eb25dfbf2dff64853/dsp/audio_cal_utils.c) and [audio ION](https://android.googlesource.com/kernel/msm-extra/+/0b448b2dd6284dd8817dd76eb25dfbf2dff64853/dsp/msm_audio_ion.c) use the real calibration buffer and its actual context-bank attachment. A matching ASM SID tag and MAP ACK do not prove equivalent CORE ownership or a safe read. The documented in-band ABI also does not prove the cause of R10 EINVAL.
* R12 checks exact APR peer identity, response length, distinct private token namespaces and ADSP GET_STATE response; performs local, read-only ASM endpoint, domain and group validation. The former mapped and in-band registration paths return errors without sending REGISTER. No mapped command (MAP, UNMAP, REGISTER), DMA allocation, DSP data reads or AFE/ASM/ADM playback program occurs in the experimental flow. Both amplifiers retain the existing mute/protection gate. No changes to device-tree/SMMU security configuration, vendor, ramdisk or vibration service.
* A valid local owner still stops at step 40 with errno 95. Further work requires proving the real stock calibration owner and normal DMA attachment lifetime; do not guess an address, SID, context bank or map range. A successful GET_STATE is not a topology registration or speaker success.

## Replay and verification

Follow the parent README to replay R10, then apply `../r11/R10-to-R11.patch` and check `../r11/R11.sha256`. Run `bash apply.sh <R11-ACK-source>` then `bash run-tests.sh <R12-ACK-source>`. Use the R11 configuration and Clang/LLD 19.1.7; rebuild full Image and DTB. The `verify-r12.sh` / `r12-ram-gate.py` tooling pins the original R11 kit, verifies the exact R7-to-R11 `dai@39` transformation, original ramdisk and loader, eight retained modules (420 versioned imports), and QEMU fixture before packaging. The config's inactive DRM_MSM_VALIDATE_XML comment may be absent after olddefconfig; no enabled symbol changes.

Cloud build: 62 source SHA-256 checks; 32 callback tests, 18 readiness tests, 18 combined actual callback/readiness tests, 24 owner fault injection cases, 11 actual mixer path cases, 5 boot-byte parser cases, 19 Windows-script fixture/static cases. Complete ARM64 Image link and DTB passed. QEMU PID1 handoff, DM names, cgroup migration, fstab and reboot observation passed; the fixture still reports pre-existing flamelog signature and repeated driver registration warnings. All 420 module references and RAM kit contract passed. No physical phone, Windows PowerShell runtime or acoustic test was performed.

| Artifact | SHA-256 |
|---|---|
| Image | 8401740bb71f04f36ebfdd3448d5b31ed8ff2febfe9af332692d2279f3f6d5d2 |
| DTB | 51ea6a2d44efe1303dd7efb37ee06f612aaf129103ebf5c820cf980374d169a2 |
| ramdisk | a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1 |
| 1-loader.img | 0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc |
| 2-ram.img | b4cdb5ef6edb02219e771911aed0de5892271158af1bb59a508fee0800cc5b93 |

See [WINDOWS.md](WINDOWS.md) for the explicit serial, root and owner check commands. The default action is read-only. The optional new mixer action reasserts the existing mute gate and executes only the readiness/query and local identity checks; stop on unexpected result. No partition flash, no slot switch, no automatic retry. Keep physical device logs private.
