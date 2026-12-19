# Independent Flame Android 17 display staging

Run on a Linux host with Python 3, binutils, sha256sum and patchelf 0.17.2.

    python3 prepare.py FLORAL HAL GPU NEW_OUTPUT

FLORAL is its-hecker/pixelos_android_device_google_coral at 938cd7d973142fa13514e3b763a2c1bb7267bbfd.
HAL and GPU are trusted, unpacked engineering artifacts from runs 50508327444 and 50509082355 respectively. The checksums verify copying only. The input trees stay unchanged.

The output is an intermediate tree, never a flashable product. device/ contains three edited source inputs. Do not overwrite a built vendor manifest or build.prop with them. stage/vendor contains ARM64 HALs, init definitions, a VINTF fragment and Mesa binaries. Preserve modes and symlinks. stage/file_contexts requires matching product policy. stage/product.properties is already included in device/vendor.prop.

Before any device use, exclude old display HAL packages, rc definitions, declarations and LiveDisplay from the engineering image. Validate the merged manifest and policy, DRM node permissions and platform symbol availability including libdrm. Mesa used Android link stubs during cross-compilation. No stub libraries are staged. Only linear RGBA is supported. No protected content, 32-bit driver, virtual display or actual panel power control is implemented here. Vsync uses a software timer.

ARM64 run 50508401231 exercised the KMS commit backend with VGEM and an active simpledrm route. It did not start Android Binder, use Adreno, validate SurfaceFlinger or establish HOME. Existing V18LIVE checks require a focused, resumed HOME and completed framework boot. The temporary phone image remains unchanged.
