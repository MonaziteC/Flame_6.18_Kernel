# Flame V18: independent Mesa NDK build check

This covers open-source Android Bionic compiler/link feasibility, not PixelOS
17 integration. Never ship NDK link stubs, retag a Dragonboard binary as a
Flame binary, or load these outputs on a phone based on this check.

## Pinned input

- [Mesa 26.1.0](https://docs.mesa3d.org/relnotes/26.1.0.html):
  `a5095e6dc2986c78f0cef4c5555dc803e93b6bfe5670e991f9e8bd49395bae19`
- [libdrm 2.4.131](https://dri.freedesktop.org/libdrm/libdrm-2.4.131.tar.xz):
  `45ba9983b51c896406a3d654de81d313b953b76e6391e2797073d543c5f617d5`
- NDK r28c, AArch64 Android API 35 (compatible API level for syntax/link
  testing; **not** Android 17 internal graphics ABI). Meson 1.9.2, Ninja
  1.13.2, Mako 1.3.10, Packaging 25.0, PyYAML 6.0.3, Bison 3.8.2,
  Flex 2.6.4, m4 1.4.19. Use matching verified archives. If using
  locally extracted Debian packages instead of installed generator tools,
  export both `BISON_PKGDATADIR` and `M4` to the extracted paths.
- Linaro's [Android 17 recipe](https://android.googlesource.com/device/linaro/dragonboard/+/57c0fe532e79cfbcdc5551def280ada2ee88d3c6/)
  pins its own vendor payload dated 20250929. It is not a source-built
  Flame-compatible graphics binary and was not used.

## Reproduce

After verifying the archives and extracting each directly beneath
`$SOURCE_AND_OUTPUT`, make the listed build tools available, then run:

```bash
PREFLIGHT_ONLY=1 bash research/mesa-ndk-preflight.sh "$ANDROID_NDK_HOME" "$SOURCE_AND_OUTPUT"
bash research/mesa-ndk-preflight.sh "$ANDROID_NDK_HOME" "$SOURCE_AND_OUTPUT"
```

The script isolates target pkg-config paths, prohibits Meson fetching wraps,
builds only libdrm and the Mesa Android EGL/GLES2 + Gallium Freedreno/MSM
path (not Vulkan, KGSL, LLVM or a ROM). It tests that the build graph includes
Android EGL, A6xx and MSM but **no** KGSL or iMapper4/iMapper5 source.
libdrm 2.4.131 built and linked in 18/18 steps. LLVM inspected both outputs:
AArch64 with Android ELF note, `libdrm.so` depends only on `libc.so`,
`libdrm_freedreno.so` depends on `libdrm.so` and `libc.so`. Observed
checksums (`libdrm.so`, `libdrm_freedreno.so`):

```
2de46cb0d067ba5bcb12a49d999a8223ee5e0058ae3a41f9159b341c70df7cb1
8b65f947797af1565d396821b3ba428ddaac8bd54f57a5e4f596ec16aaac4f51
```

Mesa configured successfully against that libdrm. The build graph contains
`platform_android.c`, 18 A6xx source units and
`src/freedreno/drm/msm/msm_device.c`; the generated GPU table has
`GPUId(640)`. A clean output directory linked all **1,215/1,215** steps
with no errors to yield three AArch64 Android ELFs. LLVM confirmed
`eglCreateWindowSurface` / `eglGetDisplay`, `glDrawArrays` /
`glGetString` exports and linked `msm_device_new` / `fd6_screen_init`.
The build did not include KGSL kernel backend source (a generic Gallium
driver descriptor named for KGSL is still present). None of the five
Android link shims is in the local install prefix. Observed SHA256:

```
5362ed7eac7742c968bd9d5211d67752c15108d2b66e374d5262507ca9e40ec8  libEGL.so
6a231239332b75db73feeb5fee6aa5fade4342485691ee82e7a9fc9056a20042  libGLESv2.so
ad38459d2b0549d1cc17becd14f4298fed0200d606b2cbdea4d0fb353e291ccb  libgallium_dri.so
```

The initial attempt put `-static-libstdc++` in the compiler binary command
instead of `cpp_link_args`. The unused linkage flag caused Meson's
compile-only capability probes to reject upstream-required A6xx macros and
warnings flags. Moving it to the link phase restored those probes; the
three formerly failing A6xx sources also passed separate syntax checks.
No upstream Mesa code was changed. This does not validate GPU firmware or
kernel ioctls on Flame.

## Why a passing NDK check is not the PixelOS 17 deliverable

`android-stub=true` uses link-only cutils, hardware, log, nativewindow and
sync shims; Mesa does not install those shims. In that build profile,
`src/util/u_gralloc/meson.build` cannot select the iMapper5 backend:
at SDK 35+ Meson only probes `ui` when using real Android dependencies.
`u_gralloc_imapper5_api.cpp` directly uses `ui/GraphicBufferMapper.h`
and generated AIDL `android.hardware.graphics.common` C++ declarations.
The platform branch also requires real cutils, hardware, log, sync and
nativewindow. NDK r28c alone does not provide that private Android platform
dependency closure. Legacy fallback does not establish PixelOS minigbm
modifier/planes/fence correctness. A working renderer must build with
matched Android 17 vendor/same-process linker inputs and validate real
Mapper metadata, not replace those inputs with stub binaries.

Next integration gate: reuse an authorized prepared PixelOS build to obtain
that exact dependency set, compile with `android-stub=false` and Android
SDK 37 plus `ui` found, and verify iMapper is present in the build graph.
Use the actual loader namespace and minigbm backend for
unprotected native-window format/modifier/plane-layout and fence validation
before claiming runtime or making a test kit. Do not change SELinux/AVB or
reuse foreign board binaries.
