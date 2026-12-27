# Flame v29r8 follow-up integration review

Base: Codex commit 12b38d695db1875e900cbf7329b2666d0e9b3db8, ACK
3dd93d5f1d922d5aa97103f2322c46b724c62e17. This is an engineering candidate,
not a release, and not a claim of verified device functionality.

## Scope and source audit

* Venus: 12b38d6 completely removes 0010 and 0016, the active codec node
  and the experimental global SMMU option. VIDEO_QCOM_VENUS remains off.
  Keep the standard ARM SMMU setup. The separate video-codec audit documents
  unresolved protocol and upstream support gaps; no codec is enabled.
* Stereo: retain Codex's SX gain correction and locked controls. The 0009
  increment enforces existing 4.5 V, 1600 mA, temperature and gain limits,
  checks hardware write failures, and selects the playback channel from the
  existing Top/Bottom prefixes. The public PixelOS device tree (86de5f04)
  and Google Flame mixer and policy XMLs establish the reference TDM path;
  reference Android ALSA control/card names still differ from the mainline
  driver. Manual low-volume stereo playback and the ordinary Android HAL
  route must be validated separately. No vendor modification.
* Display: 0012a uses the committed DSI host mode instead of a cached
  connector state, names both DRM modes, and preserves the 90 Hz mode if
  allocation of the second mode fails. Existing panel electrical timings
  and brightness code are untouched. Real 60/90 Hz enumeration and switching
  remain unverified; Ambient EQ additionally depends on real ambient-light
  and color-temperature sensor data.
* Haptics: 0018 reports valid versus unavailable existing register reads
  and expected DSP state. It changes no register writes or hardware
  protections. The pre-existing 0015 one-shot PLL retry is retained from
  Codex, not claimed to be hardware validated. Public stock driver evidence
  does not establish open-loop operation as a stable mode.
* Sensors/GNSS and Active Edge: the two acceptance runbooks distinguish
  normal vendor HAL and service dependencies from actual live data. Codex
  retained 0017; this integration neither expands its memory-sharing/DMA
  changes nor treats those changes as verified. Do not combine additional
  security-sensitive changes. CHRE/Context Hub and Elmyra are a dependent
  user-space chain, not a fictitious independent kernel input driver.

## Acceptance

First confirm cold boot to a responsive desktop, Enforcing, ordinary ADB and
existing green peripherals. Verify the audio path at low volume (left and
right independently, no XRUN or restart), DRM mode enumeration and switching
(no display regression), and haptics diagnostics (no abnormal heat or
unexpected actuation). Observe sensor service, GNSS and CHRE through normal
authorized interfaces; a listed service is not proof of real functionality.
A build, DTB check and QEMU handoff establish only packaging and a fixture
boot; the physical Pixel 4 has not been tested by this integration.

References: Google Flame panel command-mode source in kernel/msm
android-s-beta-5_r0.4; Android multiple-refresh-rate documentation;
its-hecker/pixelos_android_device_google_coral at 86de5f04/audio;
Google coral device source audio/mixer_paths_iaxxx_flame.xml and associated
policy/platform XMLs; Google stock android-msm-coral-4.14-android12L
cs40l2x.c and tables. See the per-feature runbooks for detailed sources.
