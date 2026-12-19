# Flame V18: Android 17 allocator, mapper and native window gate

This is an internal integration witness, not a new phone test release.
No target ROM, proprietary binaries, replacement shim libraries or packaged
app are included. No Android userspace was booted in this check.

## Exact Android 17.0.0_r1 closure

The [PixelOS reference manifest](https://github.com/PixelOS-AOSP/android_manifest/blob/f6569165434bab2e0e5b342d043aa873f66515c4/default.xml)
resolves these unchanged AOSP components to the tag
`android-17.0.0_r1`; it does not prove the installed phone's build ID.

| Role | Required product input (verified against the exact R1 source) |
| --- | --- |
| Allocator service | [minigbm allocator target](https://android.googlesource.com/platform/external/minigbm/+/refs/tags/android-17.0.0_r1/cros_gralloc/aidl/Android.bp): `android.hardware.graphics.allocator-service.minigbm`. Generated `android.hardware.graphics.allocator-V3-ndk` plus real Binder NDK, HIDL mapper 4.0 library and support, and minigbm shared core. Declares `android.hardware.graphics.allocator.IAllocator/default`. |
| Transport and ABI | [AIDL interface](https://android.googlesource.com/platform/hardware/interfaces/+/refs/tags/android-17.0.0_r1/graphics/allocator/aidl/Android.bp) freezes V3 against graphics.common-V7 and hardware.common-V2. Do not repoint the allocator to a guessed interface version. |
| Mapper5 | [minigbm mapper target](https://android.googlesource.com/platform/external/minigbm/+/refs/tags/android-17.0.0_r1/cros_gralloc/mapper_stablec/Android.bp): `mapper.minigbm`. Its build uses allocator-V2-ndk headers/libs and actual provider utils, independently of the V3 binder service. The exact [provider source](https://android.googlesource.com/platform/external/minigbm/+/refs/tags/android-17.0.0_r1/cros_gralloc/mapper_stablec/Mapper.cpp) exports `ANDROID_HAL_MAPPER_VERSION` and `AIMapper_loadIMapper`, and provides FOURCC, modifier and plane-layout metadata. Use the exact target's exports, not a similarly named symbol in another branch's README. |
| Shared allocator backend | [Minigbm core](https://android.googlesource.com/platform/external/minigbm/+/refs/tags/android-17.0.0_r1/Android.bp): both binaries need the **same** `libminigbm_gralloc`; select `$(call soong_config_set,minigbm,platform,msm)` to compile DRV_MSM, system DMA-BUF heap and QCOM conservative NV12 configuration. A legacy `gralloc.minigbm_msm` module by itself isn't a Mapper5 migration. |
| Framework selection | [Gralloc5](https://android.googlesource.com/platform/frameworks/native/+/refs/tags/android-17.0.0_r1/libs/ui/Gralloc5.cpp) requires a declared AIDL allocator at V2+, obtains its mapper suffix, and uses the Android declared same-process HAL loader on current releases. The instance `mapper/minigbm`, its enforcing label, and runtime namespace closure must agree. A raw forced dlopen does not validate it. |
| Mesa importer | For the current Mesa source, the iMapper5 build needs real `libui` (`ui/GraphicBufferMapper.h`) and generated graphics-common C++ headers, with real cutils/hardware/log/sync/nativewindow. Stock Android NDK r28c includes public Android/Binder NDK/NativeWindow/log and sync interface libraries, but no `libui`, `libcutils`, `libhardware`, `libgralloctypes`, `libdmabufheap`, or generated allocator/platform mapper headers in this checkout. |

Use the separate Flame graphics product configuration to build only these
targets and maintain the dependency manifests/labels. Do not put QTI graphics
and the replacement allocator into competing default service declarations:

```bash
# In an already prepared matching PixelOS tree, after product wiring
source build/envsetup.sh
breakfast flame userdebug
m nothing
m android.hardware.graphics.allocator-service.minigbm mapper.minigbm libminigbm_gralloc
m VtsHalGraphicsMapperStableC_TargetTest
```

The vendor closure and VINTF, compiled policy and loader checks still need the
actual matching product. On a valid engineering image, the platform's
[Mapper VTS](https://android.googlesource.com/platform/hardware/interfaces/+/refs/tags/android-17.0.0_r1/graphics/mapper/stable-c/vts/)
tests the real allocator/mapper pair (not a library stub). Require runtime
confirmation of the declared allocator, mapper suffix, and genuine metadata
before using visual results as Mapper5 proof. A successful Android app alone
does not prove the active mapper version.

## A real entry point, tested through native link

```bash
bash research/graphics/build_native_window_witness.sh "$ANDROID_NDK_HOME" /tmp/flame-window
```

Built on NDK r28c (arm64, SDK API 35 ABI baseline) with
`-Wall -Wextra -Werror -Wl,--no-undefined`. AArch64 Android ELF, no
RPATH/RUNPATH/TEXTREL, exported `ANativeActivity_onCreate`; imports the
system Android/EGL/GLES interfaces, not a local runtime replacement. Its
SHA256 in the verified build was
`8a39352b33524b1a65b3a53bdbab0010b77a439669efb3878e7eb506db77c990`.
The supplied manifest names the NativeActivity library; this is not a
signed or device-tested APK.

On a running Android system, the real NativeActivity window callback requires
Mesa **FD640**, rejecting vendor KGSL/software rendering false positives.
It allocates an unprotected buffer through `AHardwareBuffer`, writes it through
its real CPU mapping, waits for the returned producer sync fence, imports it
through the active EGL driver, samples it into the actual Android window
surface, verifies readback, and swaps. It repeats with a different pattern, and
reports a specific failure stage. No framebuffer data or private data are
exported. This covers the app-visible window/allocator/renderer path, not
physical panel output or achieving a desktop in the boot kit. Runtime execution
requires an Android graphical environment; this host has no such device
attached. These gates should run as part of the integrated engineering image,
not a standalone test the owner has to repeat.
