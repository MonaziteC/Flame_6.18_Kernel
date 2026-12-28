# V29r8 R21 Flame calibration correction

Apply flame-r21-cal.patch to the integrated R21 ACK tree with git apply. Run python3 test-case.py path/to/flame-cirrus-persist-source.c. Use source.sha256 with r21-ram-gate.py. Run python3 update-host.py path/to/copied-R21-Rebuild-folder once on the matching Windows scripts. Retain the existing R21 vendor and the gate-produced kit hashes. No vendor or partition changes.

The Android 13 Coral kernel branch includes sm8150-floral-audio.dtsi via sm8150-floral-common.dtsi before applying the Flame-specific audio override. The generic pair 8671 at 10 percent was used in error. Use the production non-XL override and the original integer bounds, with no calibration swap in this chain. Top L 7845..12015, bottom R 7419..11603 inclusive. Both status words must still equal one. Keep the actual original prefix, immutable source, feedback, DSP and physical checks. Do not use the stock mean substitution outside limits. No calibration payloads are logged. Kernel ABI marker prevents stale kit use.

- [Include order](https://android.googlesource.com/kernel/msm/+/android-msm-coral-4.14-android13/arch/arm64/boot/dts/google/sm8150-flame-common.dtsi)
- [Board override](https://android.googlesource.com/kernel/msm/+/android-msm-coral-4.14-android13/arch/arm64/boot/dts/google/sm8150-flame-audio.dtsi)
- [Driver mapping and bounds](https://android.googlesource.com/kernel/msm-extra/+/0b448b2dd6284dd8817dd76eb25dfbf2dff64853/dsp/msm-cirrus-playback.c#1026)

A failed old range check does not establish acceptance with the corrected table. Physical sound remains unverified.
