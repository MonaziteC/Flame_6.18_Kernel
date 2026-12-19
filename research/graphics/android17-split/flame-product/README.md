# Pinned PixelOS Flame V18 userspace graphics product

This builds the Android graphics components against a complete matching
product tree. It is not an image builder, installation guide or claim that
Flame boots under Linux 6.18. Use a **separate checkout**: the product keeps
its genuine name `custom_flame` so Flame-specific vendor conditions still
resolve. The selected test product is not another device or a reference board.

## Revisions

| Input | Revision |
| --- | --- |
| [PixelOS Seventeen manifest](https://github.com/PixelOS-AOSP/android_manifest/tree/f6569165434bab2e0e5b342d043aa873f66515c4) | `f6569165434bab2e0e5b342d043aa873f66515c4`, AOSP `android-17.0.0_r1` |
| [Floral device manifest](https://github.com/its-hecker/pixelos-flame-local-manifest/blob/78114cf3aa3dc9d6f39a1174780fda8a22f1e784/floral.xml) | `78114cf3aa3dc9d6f39a1174780fda8a22f1e784`, blob `1240db9a08b99c39aed51f0d533775b266975b3b` |
| PixelOS hardware/interfaces | `557052f4f3c8bbf3175e4dc74d428a13f298ccc1` from PixelOS-AOSP/android_hardware_interfaces |
| PixelOS frameworks/native | `3e11c2b9ced2443c1a3cfd9d839a6449318e85e6` from PixelOS-AOSP/android_frameworks_native |
| Shared device tree | `938cd7d973142fa13514e3b763a2c1bb7267bbfd`, `AndroidProducts.mk` lists `custom_flame` |
| Separate Flame vendor | `8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4`, not Coral vendor |
| AOSP graphics projects | Pinned in `40-flame-v18-graphics.xml`, subject to the two earlier split KMS/minigbm patches |
| [Mesa 26.1.0](https://docs.mesa3d.org/relnotes/26.1.0.html) | `1d7b6318b9e4f86b4bb5a60c5d5fa873deb6e517` (official AOSP mirror of upstream tag `upstream-mesa-26.1.0`) |

The PixelOS remove and pixelos snippets replace the two platform projects above. The earlier AOSP-only revisions remain valid for isolated binding experiments. The product manifest now pins the actual PixelOS forks and verifies those revisions before applying any patches. This preserves the PixelOS SurfaceFlinger and libui changes. Existing separate checkouts should reinstall the local manifest and sync before applying patches. Do not sync over local changes.

The Mesa release archive also has independently reproducible upstream
SHA-256 `a5095e6dc2986c78f0cef4c5555dc803e93b6bfe5670e991f9e8bd49395bae19`.
Use the source project in the manifest, not a reference board's prebuilt
vendor partition. Mesa's own `android/Android.mk` runs the Meson build,
links real `libui` for SDK ≥ 35, and emits the EGL/GLES/Freedreno vendor
modules. The staging audit requires actual MSM, A6xx and iMapper5 entries in
Meson's compilation graph rather than accepting an identically named
Android-stub or KGSL library.

## Source checkout and targeted build

On a configured Linux builder, run `bash build-clean.sh /path/to/new-flame-tree` from this directory to check local sockets and build tools, resolve all eight tracked project revisions before downloading the tree, then run the steps below. Repeat with the same dedicated directory to resume. It stores logs in `.flame-logs`, and after successful component verification stores the patch set, source lock and hashes under `out-flame-v18-graphics`. It does not flash a device, modify a phone or sign a release. Keep logs private if local build paths are sensitive.

Before running a build use an approved Unix host with normal local UNIX
sockets and enough RAM/disk for a complete Android checkout. Google
[documents ~400 GB for a regular source checkout and build](https://source.android.com/docs/setup/start/requirements).
The small isolated workspace used for the ABI checks was not sufficient.
Do not turn off Soong's path interposer or sandbox to run the following.

From an empty, disposable build directory, set `profile` to the absolute
path of this directory in the V18 source repository:

```sh
repo init -u https://github.com/PixelOS-AOSP/android_manifest.git \
  -b f6569165434bab2e0e5b342d043aa873f66515c4 \
  --manifest-upstream-branch refs/heads/seventeen --git-lfs --partial-clone
mkdir -p .repo/local_manifests
curl --fail --location \
  https://raw.githubusercontent.com/its-hecker/pixelos-flame-local-manifest/78114cf3aa3dc9d6f39a1174780fda8a22f1e784/floral.xml \
  -o .repo/local_manifests/10-floral.xml
test "$(git hash-object .repo/local_manifests/10-floral.xml)" = 1240db9a08b99c39aed51f0d533775b266975b3b
cp "$profile/40-flame-v18-graphics.xml" .repo/local_manifests/
repo sync -c -j8 --fail-fast --no-clone-bundle
bash "$profile/flame-targets.sh" apply "$PWD"
bash "$profile/flame-targets.sh" verify "$PWD"
FLAME_JOBS=4 bash "$profile/flame-targets.sh" build "$PWD"
```

Use the matching project-licensed Flame vendor inputs (including the
original local LFS dependencies) and any separately reviewed PixelOS device
preparation required by that tree. This entry point does not download or
execute an unreviewed preparation script, invoke a remote build service,
start a workflow, sign a phone image or flash anything. The device manifest
documentation is a source baseline, not validation of this V18 overlay.
Some PixelOS project branches float even under the pinned manifest; preserve
the resolved `out-flame-v18-graphics/source-lock.xml` **with the three patch
files** to make a particular build replayable.

## Scope and gates

- Replace only the old selected display HALs/properties, their six device
  manifest declarations, the two old `init` start directives and QTI
  LiveDisplay companion. The AOSP graphics packages supply their own VINTF
  declarations and launch configuration. Leave other vendor blobs in place:
  proprietary camera/media clients are a separate compatibility question.
- Preserve the original Flame product, vendor owner, all other HAL entries,
  AVB/SELinux/keys, QSEE/TEE/StrongBox waits and original device permissions.
  The component builder requires `WITH_AVB=true`; a targeted build does not
  establish signed boot trust. The original panel-color readiness wait is
  retained. It must be observed separately on the real device; do not invent
  this property or bypass any startup gate.
- `m nothing` must actually complete before compiling the target modules.
  The targeted audit checks the native allocator/Mapper5/Mesa, structured
  vendor APEX and relevant Mesa compiler inputs. It does not verify APEX
  signatures, full-product VINTF, linker namespaces or device output.
- Once a full product has been built in the ordinary way, also run
  `research/graphics/audit_flame_graphics.py <PRODUCT_OUT>`, the real product
  VINTF verification and Android Mapper VTS, verify APEX signatures and
  closure, then require physical HOME/SurfaceFlinger/HWC and real display
  evidence separately. Nothing in this recipe authorizes bootloader changes.
