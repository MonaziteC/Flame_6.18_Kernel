# Flame R21: Android shared-memory entry, native speaker calibration and protected routes

R20 device evidence confirmed stock Stage 5 and working USB notifications. Ordinary
Android SPEAKER routes were selected, but AudioTrack could not obtain its control
block; the actual allocator returned permission denied from ftruncate. Two
outputs remained in standby with no writes. R21 restores the Android 17 platform
memfd class policy capability (no broad allow rule and no permissive mode) and
pairs the actual vendor primary/protection HAL with the following ACK changes:

* Authenticated RX calibration/route identities 513 (normal) and 514 (stock SAFE),
  with the correct epochs and hardware ASMs/ADMs/AFE completions, and independent
  VI TX512. Genuine stock 514 selection does not borrow a 513 volume row. If the
  confirmed V3 volume database has no instance table for the normal app types,
  only the legitimate empty type-12 ingress is accepted; no DSP ACK is invented.
* Safe 514 admits Bottom/right I2C 0x40 only, and only after matching real playback
  and calibration, both VI paths, hardware health and gain readbacks. Left must
  remain disabled/muted. Normal duplex paired 513 protection stays enabled. An
  unproven route never opens a speaker. Errors retire/quiesce safely.
* MM1 24-bit playback has the matching S32_LE transport and HAL conversion to
  Q31-aligned samples. MM5, 16-bit PCM, capture and other devices are unchanged.
* Standard ALSA verbose status reporting only. No extra PCM sample collection or
  access grants. Enforcing, previous DTB/USB implementation and original ramdisk
  and loader remain. Do not mix with a previous HAL/vendor pair.

Apply R20-to-R21.patch on an *integrated* R20 ACK tree, not at the raw repository
root. On an isolated checkout run `sh apply.sh /path/to/R20-ACK`. Apply the HAL
patches in native/README.md and the exact config fragment to the active R20
configuration; the expected whole uncompressed config SHA is in build-evidence.json.
Build the same R20 target set `Image Image.lz4 qcom/sm8150-google-flame.dtb modules`
for arm64 with LLVM. Use `sh tests/run.sh /path/to/R21-ACK /path/to/R21/hal`
and the retained R20 regressions.

Verify the booted kernel and matching vendor before any stock calibration. See
R21-AUDIO-ACCEPTANCE.zh-CN.md for the split between genuine runtime conditions and
reproducible offline evidence. QEMU proves PID1 handoff only, not an actual Pixel 4
speaker. No vendor image, proprietary calibration files, raw device logs or
host-specific paths are distributed as public research source.
