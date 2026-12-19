# Android 17 graphics: frozen ABI and real Soong boundary

## Built locally

The Android 17.0.0_r1 host AIDL prebuilt ran against its own matching host
libc++. Using the tagged hardware/interfaces `0162af698935100a590b7359581ac8b1b80693e5`
and Binder C++/NDK/platform headers from frameworks/native
`ae266dcb706d083868578cfedce381ef44488a07`, Soong's upstream AIDL hash tool
confirmed these frozen interfaces, then the upstream AIDL compiler and NDK
r28c compiled every generated C++ source for AArch64 Android:

| Frozen interface | AIDL / ARM64 objects | Frozen API hash |
| --- | ---: | --- |
| hardware.common V2 | 3 | `c32ddfdeb69c6e4a8a45519e6f9a39c4b66fd99f` |
| graphics.common V7 | 28 | `83e58c8276ecf8c32a567b3830cd4d1c0b43bfdb` |
| drm.common V1 | 2 | `1b5e9159609b3aa05e2c7158f3a1488fda2250d1` |
| graphics.allocator V2 | 4 | `9499fec09c544e9de5be3c87125721600f8ade66` |
| graphics.allocator V3 | 4 | `b061131f0ee5260aa8f779bf3569dfc861a1b89c` |
| graphics.composer3 V5 | 61 | `07c2ff93a65553c0f274ab0f688fd55f42402fac` |

102 AIDL files, 102 real AArch64 compilation units, six archives. Mapper5
needs allocator V2's descriptor ABI while the Binder allocator service
uses V3. Composer3 V5 imports **drm.common V1** in addition to graphics.common
V7 and hardware.common V2. The archive variants are independent: do not link
both allocator versions into one ELF. IAllocator V2/V3 and IComposer V5
AArch64 objects contain the original Binder creation entry points and a
reference to real `AIBinder_markVintfStability`; no injected Binder library
or disabled VINTF stability macro.

Run the [build script](build_frozen_aidl.py) with the exact inputs:

```sh
python3 build_frozen_aidl.py \
    "$AOSP/hardware/interfaces" \
    "$AOSP/prebuilts/build-tools/linux-x86/bin/aidl" \
    "$AOSP/system/tools/aidl/build/hash_gen.sh" \
    "$ANDROID_NDK_R28C" "$AOSP/frameworks/native/libs/binder/ndk" "$ABI_OUT"
```

The working host `aidl` SHA-256 was
`ef7dbae179835f556eeda07c09820d392727cc19db0e41218b9b20e348b4dfe5`;
its adjacent host libc++ was
`613fd08cc473b0a3ebbe51550cf5166c1c7561af7d8562051e10910335cd35f4`.
The older host libc++ from NDK r28c does not satisfy the A17 compiler, so
retain the release-matching host runtime. These are ABI archives compiled
against the platform headers, not linked services or replacements for
Soong outputs.

## Real Soong attempt and blocker

The isolated [official AOSP tag](https://android.googlesource.com/platform/manifest/+/refs/tags/android-17.0.0_r1/default.xml)
included original Soong, Blueprint, build/make, release-config, matching
Go 1.25.4 and AOSP host tooling. The standard `source build/envsetup.sh`
and `m -j2 nothing` bootstrapped the actual Go `soong_ui` ELF on x86_64, at
SHA-256 `7dc96a90caf0e9f9ebba98a3f7506e3d373ff546341b314f13cc5b2e51f6b377`.
This was a generic AOSP host bootstrap on a sparse tree, not a PixelOS
target image. The product graph was not evaluated. Host execution exited
when opening the UNIX-domain path-log socket was denied
(`Failed to listen for path logs: listen unix …/.path_interposer_log:
socket: operation not permitted`). No interposer, permission or security
check was disabled. The build also reported about 9.73 GiB RAM; the
existing workspace had little free disk space after the narrow bootstrap.
A full [AOSP checkout and build](https://source.android.com/docs/setup/start/requirements)
requires much more than this workspace provides.

An appropriately provisioned Android host and a full matching Flame
product closure are still needed for actual Soong builds of
`mapper.minigbm`, `android.hardware.graphics.allocator-service.minigbm` and
`com.android.hardware.graphics.composer.drm_hwcomposer`. In particular,
the allocator has a real legacy Mapper 4 HIDL dependency; the Mapper5 C
ABI provider, Composer vendor APEX, Mesa iMapper5 integration and
enforcing VINTF validation are separate from the compiled AIDL archives.
No reference-board vendor pack was treated as a Flame artifact, and no
device or external CI was used.

The same genuine Soong entry point was also given those three explicit build
targets. It exited with the same UNIX-socket failure before product
evaluation, rather than reporting a HAL or packaging error.
The tagged `hidl-gen` and original libhidl
`061055fc4dad78e5d25a77d9217001794656f16b` nevertheless generated 15 C++ HIDL
compatibility files, including the nine Mapper 4 files and graphics.common
1.0–1.2 headers. Reproduce with `build_mapper4_hidl.sh`. These are generated
bindings, not a linked HIDL library or the stable-C Mapper5 provider.
