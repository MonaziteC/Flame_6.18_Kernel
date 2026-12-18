# Pixel 4 V18: public compatibility baselines

- Google maps Flame and Coral to android-msm-coral-4.14-android13:
  https://source.android.com/docs/setup/build/building-pixel-kernels#legacy-pixel-kernels
- Google's TP1A.221005.002.B2 release maps the Android tag android-13.0.0_r31
  to the device kernel tag android-13.0.0_r0.21 (Linux 4.14.276):
  https://groups.google.com/g/android-building/c/jui3Y5ZgHTo/m/0LS6FSPNCAAJ
  https://github.com/aosp-mirror/kernel_msm/blob/android-13.0.0_r0.21/Makefile#L2-L4
- The GrapheneOS Auditor project archives both normal and StrongBox hardware
  attestation samples from stock Android 10 QQ3A.200605.001 on both devices.
  Both security-level fields in the normal samples are TEE and both in the
  StrongBox samples are STRONGBOX. This is evidence of genuine hardware paths
  on the original system, not evidence of service availability on 6.18:
  https://github.com/GrapheneOS-Archive/AttestationSamples/tree/main/Pixel%204
  https://github.com/GrapheneOS-Archive/AttestationSamples/tree/main/Pixel%204%20XL
- The lineage-20 manifest's 4.0/default and 4.1/strongbox entries are evidence
  of configuration, not a passing run or a transplant compatibility result:
  https://github.com/LineageOS/android_device_google_coral/blob/lineage-20/manifest.xml
- Linaro's AOSP board change records physical DB845c/RB5 booting to Android UI
  with Linux 6.7; the DB845c product uses DRM composer, Mesa/Freedreno and MSM
  minigbm. This validates the architecture on a reference board, not Flame:
  https://android.googlesource.com/device/linaro/dragonboard/+/dc57023acdbdb7d9d50d7ddc897a58b3df40a2c7
- No verified public Flame 6.18 record was found showing both Android HOME
  and both real hardware security paths. QEMU split scanout proves a kernel
  graphics path only; it cannot substitute for the stock service check or for
  physical Pixel 4 graphics and Android integration.
