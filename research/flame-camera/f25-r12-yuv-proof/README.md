# R12 optional processed Camera2 proof

Actual reviewed optional APK (not included in source-only Git) 41361
bytes SHA 5dd73a80b2ab84c6b719a92045adff0c28cb12975fa8243e7668fb252fb1ac03,
org.flame.yuvprobe v3/0.3-r12-review, built official Android17 SDK,
25 host synthetic fixture cases, D8/aapt2/zipalign + signature v3 PASS.
Exact release 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus.
Same prior disposable local test certificate SHA
ecf957f73f4f4e46713506d57dfedf68a5db20874883be4e0016f5cfd982d8ea allows
normal update if prior R11 probe installed. No key/binary in source.
Source app behavior unchanged from R11 proof beyond version and exact
release pin. User installs/opens/taps once with normal CAMERA grant only
if optional after native/C2 and stable sensors; no automatic install.

The Windows camera source is fail-closed until root substitutes exactly
once final reviewed Common SHA, core SHA (only original or new checked),
and actual expected frame-sync boot mode N/Y/ABSENT. Mode Y requires exact
matched new AGC core and kernel with explicit framesync trace; cannot
activate runtime, no adb root or extra allocator action or GCam. The outer
must pin finalized helper hash in candidate-lock before use. N/ABSENT
reports only real processed camera result, no claim frame-sync.
Camera script verifies actual app SHA, release/slot/boot/system_server,
existing authorized debug domain and exact vendor libraries, fresh one-pass
Camera2 image/result proof and cleanup. If Y, additional isolated fresh
trace rows must include at least eight exact matched consecutive CSI/VFE
frames, no errors, no wrong route, no missing/truncated trace. Neither
CSI SOF nor VFE EOF equals proven optical SOE; calibration/RAW/hardware
encoder/GCam remain unproven. No automatic retry or launch.
