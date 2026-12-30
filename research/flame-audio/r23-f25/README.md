# Pixel 4 (flame) Linux 6.18 audio — R23-F24 diagnostics and R23-F25 protected 0.0 dB PCM

Target: Google Pixel 4 (flame), ACK 6.18.39, the R23-F23 integrated protected audio research baseline. Source-only checkpoint on develop. The F23 baseline and reproduction details are documented in [r23-f23](../r23-f23/README.md).

## F24 real-device diagnosis

Operator-provided F24 hardware readback: both CS35L36 devices (I2C `4-0040` and `4-0041`) passed the other closed-state hardware expectations. The remaining mismatch was the digital amplifier volume register `CS35L36_AMP_DIG_VOL_CTRL` (`reg=0x6000`).

| | Register value | Gain | ALSA control value |
|---|---|---|---|
| Actual readback | `0x0000b980` | −26 dB | 608 |
| Expected protected PCM state | `0x00000000` | 0.0 dB | 816 |

Root cause: `sm8250_flame_late_probe()` unconditionally applied `FLAME_DIGITAL_MAX=608` to the digital PCM controls and their platform maximum, including when the protected DSP audio binding was present. The protected closed-state checking expects `CS35L36_SAFE_PCM_REG` (raw zero). This mismatch blocks the protected output path; it is not a justification to bypass the guard.

F24 adds rate-limited codec read failure, value/mask/expected mismatch and latched-fault diagnostics, CORE V3 Ready return-code change logging, and actual Cirrus configuration/AFE protected TX and RX START ACK progress counters.

## F25 repair

Apply [f23-to-f25.patch](f23-to-f25.patch) to the **already integrated R23-F23 research kernel**. It includes F24 diagnostics and the F25 change.

The default unprotected ceiling remains 608 (−26 dB). Under `CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH`, only a Flame card with a valid `flame_binding` selects `FLAME_PROTECTED_PCM_0DB=816` (0.0 dB, raw 0x000). Both control initial values and mixer platform maxima use the same selected ceiling. Existing genuine calibration, DSP protection, physical mute/unmute gates, fault handling, and live feedback remain in charge of output; the patch does not forge ACKs or force unmute. This research overlay is not applied to the default driver patch queue, which lacks the F23 protected owner/diagnostic dependencies and explicitly caps the unprotected path.

## Binary invariants and device result

Operator-reported binary verification against the baseline:

- `__kcrctab`: 75,480 bytes, unchanged.
- `.BTF`: 8,889,502 bytes, unchanged.
- `.BTF_ids`: 4,616 bytes, unchanged.
- `cpu_switch_to`: identical to baseline.

Tested package: `Flame-R23-F25-ProtectedPCM0dB-RAM.zip`.

SHA-256: `7417344023e5ad855c9327b063d2c3ffdc539624ee282100be28aa2feed94ec9`.

**Real-device result (operator reported): R23-F25 booted on the Pixel 4 and successfully produced audible speaker output.** This is actual playback, not a host-test or QEMU claim. This source checkpoint records the supplied diagnosis, patch and test outcome; it does not independently rerun the physical test or claim full audio-feature/thermal/long-term regression acceptance. No vendor/system partition changes, firmware or private device logs are included here. Preserve the observed protected PCM path for subsequent feature integration.
