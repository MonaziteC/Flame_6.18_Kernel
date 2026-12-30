# Android17 vendor camera transport build (source only)

This source creates the **actual AOSP legacy HAL3 HIDL 2.4 transport** for
Flame. It loads a real camera module by the existing Android libhardware
`hw_get_module(CAMERA_HARDWARE_MODULE_ID)` path. It is not the camera emulator,
not an external/virtual provider, not a fabricated enumeration. It neither
registers any extra camera IDs nor changes system files, kernel, vendor image,
SELinux policy or a device. The real libcamera HAL3/SoftISP module is developed
separately.

## Pinned public dependencies

Public source is from immutable Android tag `android-17.0.0_r1`; all
`https://android.googlesource.com/platform/<repo>/+archive/refs/tags/android-17.0.0_r1/<source-dir>.tar.gz`
fetches are small targeted subtrees, not a complete AOSP tree. Unpack into a
new sparse tree (never an existing build). Do not follow archive symlinks to
paths outside the tree. The source directories below are the layout consumed
by the script; use the regular header files from the indicated original
public include directories. Generated headers/sources are local build
intermediates, not checked into source control.

* `hw/camera`, `hw/graphics`, `hw/common`: platform/hardware/interfaces
  camera, graphics, common dirs. Exact verified commit
  `0162af698935100a590b7359581ac8b1b80693e5`. Fetch official root `current.txt`
  into `hw/current.txt`.
* `src/libhidl`: public platform/system/libhidl, base and transport headers +
  .hal sources; exact commit `061055fc4dad78e5d25a77d9217001794656f16b`.
* `src/libhidlmemory`, `src/libhwbinder`: corresponding official memory
  mapping and hwbinder include trees.
* `src/libui`, `src/libnativewindow`, `src/arect`, `src/math`,
  `src/libgralloci` (gralloctypes), `src/binder`,
  `src/binder-ndk-cpp`, `src/binder-ndk-ndk`,
  `src/binder-ndk-platform`: platform/frameworks/native public include
  subtrees libs/ui/include, libs/nativewindow/include, ARect include,
  libs/math/include, libs/gralloctypes/include, libs/binder/include,
  libs/binder/ndk/include_cpp, include_ndk, include_platform respectively.
* `src/libhardware`: platform/hardware/libhardware include_all; actual
  camera3.h, camera_common.h, gralloc.h. `src/hardware-legacy`:
  platform/hardware/libhardware_legacy/include.
* `src/libbase`: platform/system/libbase/include. `src/liblog`:
  platform/system/logging/liblog/include. `src/libcutils`,
  `src/libutils`, `src/binder-utils`, `src/graphics-base`,
  `src/sync`: platform/system/core corresponding public include dirs,
  including real libutils/binder/include (do not substitute symlink contents).
* `src/libfmq`: platform/system/libfmq/include, plus base/fmq in
  `src/libfmq-base/fmq`.
* `src/camera-metadata`, `src/metadata-private`, `src/metadata-src`:
  platform/system/media camera/include, private/camera/include, and
  camera/src. Includes actual camera_metadata.c; preserve its security log ABI.
* `src/media-plugin`: frameworks/native/headers/media_plugin (includes
  media/openmax required for the genuine HAL1 compatibility source, although
  Flame's real HAL3.3 is used).
* Exact official prebuilt platform Clang `clang-r584948` selected by
  platform/build/soong cc/config/global.go: platform/prebuilts/clang/host/linux-x86
  tag android-17.0.0_r1, `clang-r584948/bin/clang-22` Git blob SHA1
  `8035d6dda3c22ada763590f7983abd228ae81e80`, 153636448 bytes. The exact
  aarch64 platform `android_libc++/platform/aarch64/include/c++/v1` config in
  `src/platform-cxx` and standard include/c++/v1 in `src/clang-cxx`. Real
  platform ABI `std::__1`; do not force namespace flags or replace with NDK
  C++ headers. NDK r28c supplies Android35 C sysroot and linker. Actual
  Clang22 needed for native libc++ builtins, not a fake shim.
* Matching official host `hidl-gen` SHA256
  `9a3101a5a1c5db874ad661573cb60b324cea328954a10c9c750dcf3b6bd96863`,
  `aidl` SHA256
  `ef7dbae179835f556eeda07c09820d392727cc19db0e41218b9b20e348b4dfe5`,
  and matching host libc++ SHA256
  `613fd08cc473b0a3ebbe51550cf5166c1c7561af7d8562051e10910335cd35f4`.
  Use official host tool builds; do not hand write generated headers.

Generate interfaces by running `generate-interfaces.sh` from this sparse
root. 26 HIDL packages generated; 24/24 camera HIDL hashes match official
current.txt (including accepted bugfix alternatives). AIDL frozen common V2
and graphics common V7 generated with 3+28 actual .aidl files. A fresh
independent run of the provided generator succeeded (228 generated HIDL
files, 125 AIDL intermediate files), verifying both AIDL source hashes
against official frozen values as well as all 24 HIDL hashes.

For the real target link, provide authorized local ARM64 vendor shared
libraries (not published or copied to GitHub). Existing F15 vendor includes
libc++.so, libhidlbase, libbinder, libutils, libhardware, libui, libfmq,
libhidlmemory, graphics HIDL Mapper interfaces, camera common@1.0,
device@1.0 and @3.2, provider@2.4. Exact official source-generated missing
device @3.3, @3.4 and @3.5 are built by script. Match target system liblog
(and if needed sync), not random host libraries. For development proof
official Android17 reference build 17174557's arm64-only phone target_files
liblog/libsync/libexif extracted by per-entry ZIP HTTP range, CRC verified;
this reference is compile/link evidence, **not user's on-phone system
identity**. Actual metadata implementation is compiled locally as private
SONAME libflame_camera_metadata.so rather than replacing a global lib.

Before building, apply the narrow reviewed source patch in the sparse
`hw` subtree:

```sh
cd hw
git apply --check /path/to/0001-aosp-camera-legacy-import-fail-closed.patch
git apply /path/to/0001-aosp-camera-legacy-import-fail-closed.patch
cd ..
```

This patch only rejects null/uncached or unconfigured stream buffers and
failed imports; it does not alter legitimate HIDL camera IDs, mapper policy,
AOSP HAL API or device permissions.

Run `build-provider.py --help` and supply these paths plus Exif headers/lib,
a new output directory. No network fetching of proprietary libraries; no
library stub; no policy weakening. Existing libc++_shared is separate NDK
HAL3 ABI, not linked to this provider C++ transport.

## Observed proof

* All 30 actual C++ TUs compile (HAL1, 3.2, 3.3, 3.4, 3.5, helper, genuine
  provider and generated HIDL 3.3–3.5). No RTTI/no exceptions as standard
  platform HIDL ABI. Actual AOSP camera_metadata C implementation compiles.
* HIDL 3.3 SHA256 2d6ab0ab877cafe6a374d26166c62b15d0007f8eeefbd16fd4cad0397768b354;
  3.4 d6d9f46b91f8e966746a6843531ab8b0e9f30e9a4bba052333203eb0515c2abe;
  3.5 6066a9062aeccfe22bc9ea28c79afe6e69a403c8196e6cf79de43ff6ab5b3cdc.
* Original successful private metadata build SHA256
  7d67b898ee0a7bf59e3461c429b42aa61da69c09a030ff75cd0b698aba0b64bb,
  genuine provider with that unique metadata SONAME SHA256
  044be8bc190428c9bd6a2539d3c8b5fe0d5b922103832774d2e0174daba61133,
  real ARM64 PIE Android35 /system/bin/linker64, all links --no-undefined.
  Cross-review hardened provider final SHA256
  2f292f6aa6aba70c9a53a6162aad25e56aef350616b46e6f3ac27c29e47be4d1,
  patch SHA256 31a4a4a4aa32442bfdeb0256f20f5f189aa52bfade657e47b72b96f0e36e1859;
  all three touched sources recompiled and complete link passed.
  A fresh portable hardened build succeeded, 30/30 C++ TUs + actual metadata C,
  all three HIDL DSOs, private metadata and provider PIE links. Independent
  script output provider d457f15c960174cc7beb5c687af65b4962663a662f38ac045c356335766b519e.
  Rebuild SHA may differ due tool paths/optimization; symbol and runtime gates
  matter, not a claimed binary identity. These binaries are not part of this
  source archive.

Actual F15's original camera provider manifest fragment is AIDL v1
`internal/0` (despite @2.7 filename), existing camera module variant
`camera.msmnile.so`. Official FCM7 allows HIDL2.4–2.7 and AIDL1; actual
loaded framework/VINTF must be checked before vendor-only integration.
Do not run competing providers or patch proprietary binaries. Existing vendor
file_contexts allow the official `android.hardware.camera.provider@2.4-service_64`
path, standard camera group and camera device labels. Original official
AOSP service rc is the model, not a broad new SELinux rule.

## Additional runtime blockers proactively addressed

Current F15's actual camera domain generic sysfs restrictions require
bounded real /dev media graph dev_t enumeration, not permissive SELinux.
DMA system heap is 0444 system/system, so the proper AOSP Android read-only
heap open is needed (allocated DMA FD itself O_RDWR), naming is best effort.
Do not change node modes. AOSP standard no execute_no_trans rule for camera
domain means valid genuinely signed in-process IPA is required instead of
trying to force an isolated executable or bypass signature. Existing vendor
BoringSSL libcrypto exports all libcamera actual RSA-SHA256 verification
symbols. The source verifier was compiled/linked against it and exact
public Android17 BoringSSL headers; final IPA signing is a normal upstream
build step, after any ELF strip/install changes. Do not ship signing private
keys or extracted vendor libraries.

The physical RAW10 chain has been device-validated independently; this
provider transport has no physical frame test yet. Camera2 enumeration,
real preview/JPEG, request cancellation, VINTF/linker namespace and
SELinux Enforcing device verification remain required before any release.

### Actual vendor format and ownership proof

The actual issued vendor minigbm library has SHA256
203fda7cf6f5f012623d237049ec340a740dc36a4718cf7f77070c1274f951ea. Read-only
symbol/disassembly evidence of `drv_resolve_format_and_use_flags_helper`
matches official Android17 minigbm drv_helpers.c: flexible YCbCr -> NV12;
implementation-defined format -> NV12 only with camera usage (mask 0xc0).
MSM linear combination includes camera usage; UBWC combination omits camera
and software-write flags. Official HIDL 3.3 convert.cpp transfers actual
HAL output producerUsage unchanged. The real Mapper5 bridge still validates
every allocated buffer (linear modifier, Y/Cb/Cr or R8 BLOB, stride, bounds).
Actual Mapper5 importBuffer clones and retains handle, and freeBuffer
releases/closes/deletes that clone. Independent HIDL and HAL3 imports have
separate ownership; no private handle packing or guessed fd fields.

F6/F15 vendor CIL contains policycap memfd_class; actual ACK candidate
supports security_inode_init_security_anon(MEMFD_ANON_NAME). Android17
standard self memfd_file create/read/write/getattr/map and current ftruncate
ATTR_FILE -> FILE__WRITE support legitimate in-process SoftISP stats/params.
Never enable permissive policy or bypass an observed access denial.
Actual vendor libc++_shared compared against NDK r28c: only four NDK exports
absent; final camera core/HAL/IPA/mapper/exif imports none of them. Reuse
existing runtime, do not replace unrelated global vendor runtime.
