# R6 Flame: 64-bit Mesa DRM enumeration fallback

A narrowly scoped Android userspace change. The only installed file is
`/vendor/lib64/libdrm.so`; retain R5 mode, uid/gid, and
`u:object_r:same_process_hal_file:s0`. Do not change 32-bit, system,
permissions, properties, SELinux policy, display configuration or camera metadata.

## Rationale and limits
Before the first recorded CameraService connection, Google's camera package died in
HWUI RenderThread preload → requireGlContext → EglManager initialize/createContext;
eglInitialize had already returned EGL_NOT_INITIALIZED. Pixel 4 XL / Linux 6.17
camera and FD640 successes are V4L2/CAMSS, libcamera simple software ISP and Linux
Mesa/Wayland evidence, not Android EGL/mapper/Camera3 or Google Camera verification.

Both 64-bit EGL and Gallium in the R5 vendor image import drmGetDevices2 and
drmGetDevice2. Their libdrm implementation uses opendir(/dev/dri). The shipped
policy grants the common Android app domains directory listing on the generic
device label separately, but does not add that grant to google_camera_app; it
labels /sys/class/drm sysfs_gpu and authorizes appdomain on that GPU index.
R5 did not log the actual /dev/dri label, live sysfs link targets, the package's
libdrm namespace, or a device-level EACCES from that PID. This is a testable
cause, not a claim the application is fixed.

On EACCES/EPERM only, try /sys/class/drm *as an index*, strictly accepting
card[0-9]+ and renderD[0-9]+ names. The real, existing libdrm code still checks
each /dev/dri/<entry>, char-device type, DRM sysfs membership and bus/uevent data.
No nodes, metadata or samples are constructed when the device denies access.
Regular successful device lookup is unchanged. No new DT_NEEDED libraries.
The process can emit up to four "FlameDRM class index" syslog messages. They
report lookup errors, not EGL or camera success.

## Reproduce
Use the unmodified public AOSP external/libdrm revision
`12b44e2c3b5186a7e84a5f21830b077cb8587861` (tag android-17.0.0_r1).
Build tools: Linux x86-64, Android NDK r28c 28.2.13676358 (API 33 ABI).
Provide the user's R5 vendor/lib64/libc++.so as an existing link-only input;
its hash is checked by build.sh and its bytes are not copied into the deliverable.

    FLAME_R5_LIBCXX=/absolute/path/to/R5/lib64/libc++.so \
    ANDROID_NDK_ROOT=/absolute/path/to/android-ndk-r28c \
    bash build.sh /absolute/path/to/libdrm /absolute/path/to/output
    bash test.sh /absolute/path/to/libdrm
    python3 abi-audit.py R5/lib64/libdrm.so output/libdrm.so \
            R5/lib64/egl/libEGL_mesa.so R5/lib64/libgallium_dri.so

The host tests exercise the upstream public functions with a synthetic DRM
index/device boundary only. They check baseline failure, positive fallback and
closed failure modes. ASan and UBSan are enabled; LeakSanitizer is disabled in
the traced build environment. R5 ABI audit checks all exported symbols, the
direct EGL/Gallium DRM imports, DT_NEEDED, SONAME and import version requirements.
Target validation still requires original camera launch, process crash info, device
labels and live EGL + real camera preview/frame. Successful lookup is not preview.
