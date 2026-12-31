# Flame F25 camera/SSC R6
Vendor-only candidate on the exact R5 image and unchanged F25 CamSSC R2 RAM kit. No ACK changes, no system modifications, no new SELinux allow rules, no audio changes. This is a candidate, not a hardware success report.

R5 enumerated only virtual/fusion sensors; true accel/gyro/magnetic/light/proximity/pressure not available. It also registered the camera provider/device but Google Camera died in HWUI/EGL before an actual camera session. The new build:
* Listener: preserves pinned-FD confined reverse filesystem routing and fixes Qualcomm method19 for exact absolute registry paths, without physical persist writes. Removes optional repeated dynamic discovery of /dev in this legacy fixed DSP client. Final mutual review also fixed SOCROOT O_PATH acquisition and ID31 bounded real directory stat; exact version sentinel alias only.
* Gate: independently subscribes to SUID discovery updates (APSS/WAKEUP matching the stock wire format); short real non-wakeup accel/gyro streams, bounded and validated. The Android HAL itself is not replaced.
* EGL: 64-bit libdrm fallback using existing permitted sysfs GPU class only after directory access denial, validating actual DRM device nodes. No manufactured devices or skips. R5 evidence indicates EGL initialization failure, but exact cause is not yet established on hardware.
* Camera: two-row RGB-to-YUV conversion reduces full-frame intermediate storage and preserves pixel output. Existing HAL and IPA retained.
* Collector: finite ordinary Android event probe, independent SSC query and bounded camera launch/log collection. No personal photos read.

Coral 6.17 reference: https://github.com/HemangKumawat/omarchy-mobile/blob/coral-bringup-docs/device/coral/NOTES.md ; genuine Linux QMI/QRTR streams and libcamera pictures, but not Android HAL or Google Camera. See per-module READMEs for source reconstruction and pinned upstreams. No proprietary images or vendor binaries are included in this repository. Use your own exact image and local built payloads with the six-file lock. Delta distribution reproduces the released image; fresh filesystem assembly may differ in timestamps. Python build wrappers require their documented toolchains.

Acceptance: audible playback unchanged, actual Android sensor callbacks for each hardware sensor, Google Camera launch/preview/capture (the latter two not established yet). Offline ABI, regression, ext4, hash and collector tests are not hardware verification.
