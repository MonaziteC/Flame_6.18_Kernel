# Flame R17 native audio HAL source (private device integration)

## Pinned public source and reconstruction

Base public CAF/LineageOS source: `https://github.com/LineageOS/android_hardware_qcom_audio`, commit `3ac0f60c063abd720724c6ee2734eed8c0910faa` (SM8150 line). This commit is present at [GitHub](https://github.com/LineageOS/android_hardware_qcom_audio/commit/3ac0f60c063abd720724c6ee2734eed8c0910faa). The earlier fetched source archive SHA-256 was `1de5903e0931a88941beb7baaacbf958c51129c128b5afb8fc7bad423a30a071`. Preserve upstream SPDX/license notices. The two patches contain project-authored adaptation to that public source, not proprietary HAL code. They apply in order:

```sh
git clone https://github.com/LineageOS/android_hardware_qcom_audio.git caf-flame-r17
git -C caf-flame-r17 checkout --detach 3ac0f60c063abd720724c6ee2734eed8c0910faa
./apply-source.sh caf-flame-r17
```

`apply-source.sh` requires a clean independent checkout of that exact commit. It checks each patch before applying it and verifies a manifest of the 59 final source/header files. Both patches reconstructed that exact source byte-for-byte in an independent local copy of the pinned source mirror. Do not apply them to a different CAF branch. No original vendor binary, extracted OEM ACDB assets, per-unit calibration, build artifacts, user logs, or full original audio policy XML are included.

## Build (Linux x86_64, ARM32 Android ABI)

The tested build compiled all 21 sources fresh (20 primary objects and 1 protection companion) and linked both ELF32 ARM libraries with `--no-undefined`, RELRO, NOW, NX stack. HMI remains a 128-byte object and the primary SONAME remains `audio.primary.msmnile.so`. The new primary's 18 DT_NEEDED entries are an exact subset of the original Pixel 4 primary's 21; the companion uses existing genuine vendor dependencies. No missing symbol was stubbed at runtime. There is one inherited deprecation warning from Android's binder API; no compile or link errors.

Provide explicit paths to genuine development inputs. The build script does not download, distribute, or deploy them:

- `NDK_LLVM`: Android NDK r28c `toolchains/llvm/prebuilt/linux-x86_64` (target `armv7a-linux-androideabi35`).
- `PLATFORM_CLANG`: Android 17 platform clang 22 toolchain, matching libc++ header release r584948.
- `PLATFORM_HEADERS`: public AOSP header bundle containing `libhardware-all`, `libcutils`, `liblog`, `libbase`, `libsystem`, `tinyalsa`, `libutils`, `libutils-binder`, `binder`, `binder-ndk`, `binder-cpp`, `binder-platform`, `libcxx-platform-config`, `libcxx-r584948` include trees.
- `AOSP_COMPAT_INCLUDE`: public AOSP compatibility headers (audio utils, hardware/audio, system audio, HIDL, tinycompress and configuration interfaces used by this CAF source).
- `POWER_GENERATED_INCLUDE`: official HIDL Power 1.0–1.2 headers from AOSP VNDK30 plus stable Android 17 Power-V1 AIDL generated with SDK37 aidl (`--structured --stability=vintf`) from android-17.0.0_r1 `hardware/interfaces/power/aidl/aidl_api/android.hardware.power/1`; the frozen Power-V1 AIDL hash is `d5bbe80a8c4df49931e8453f3138820e82dc525c`.
- `VENDOR_LIB32`: authorized offline original matching Pixel 4 vendor `/lib` directory. This supplies the genuine existing shared libraries only for symbol linking; don't include their bytes in Git.
- `BINDER_NDK_LINK`: official 32-bit VNDK34 LLNDK `libbinder_ndk.so` development import, pin `912e0c51bc2557a8d4b396bad1b6e39fe4c0b358`, SHA-256 `e98661774b1299473fb14bd873fef57719c1a6c126462a6176f1be7989284ec6`. This import is not a runtime library and must never be deployed.

Example, replace every placeholder with your actual authorized local development directory:

```sh
export NDK_LLVM=/path/to/ndk/toolchains/llvm/prebuilt/linux-x86_64
export PLATFORM_CLANG=/path/to/clang-22
export PLATFORM_HEADERS=/path/to/android17-headers
export AOSP_COMPAT_INCLUDE=/path/to/aosp-compat-include
export POWER_GENERATED_INCLUDE=/path/to/official-power-generated-include
export VENDOR_LIB32=/path/to/authorized-offline-vendor/lib
export BINDER_NDK_LINK=/path/to/official-vndk34-llndk/libbinder_ndk.so
./build-native.sh caf-flame-r17 output-r17
```

`expected-artifacts.json` records the exact verified reference build hashes and authored XML hashes. Rebuilding with changed compiler paths/versions can affect bytes; do not deploy a differing binary without repeating ABI, dependency, and paired kernel checks. `native-source.sha256` verifies the source reconstruction independent of checkout location.

## Runtime contract and protected playback

The actual ALSA card is `Google-Pixel-4`, not an IAXXX alias. The original board-wide ACDB inputs (whole exact original dataset plus common AVS asset) stay unmodified and are exposed under the real native name only as same-inode hardlinks inside a separate offline vendor candidate. See `profiles/stage_native_profile.py` for validation of this authored profile. Read-only runtime hashes are mandatory; no SKU/persistent file overrides. The stock `audio_io_policy.conf` original SHA `b90e2df9fcb28a3c980265963417242075f7ee4b3e8c6f2575a2d962bc8473db` is pinned, not modified or distributed. The only authorized framework XML adjustment is narrower deep-buffer rate advertisement (48 kHz instead of 44.1/48 kHz); `prepare-deep-policy.py` verifies the actual original file hash, exact sole profile marker and deterministic output hash, leaving all other source XML bytes unchanged. It requires separate offline input/output. Primary is already 48 kHz.

Only the real MM5 primary PCM13 48 kHz stereo PCM16 and MM1 deep PCM0 48 kHz stereo packed PCM24 are qualified in this native profile. The latter repacks losslessly into actual ALSA S24_LE in bounded chunks, without audio scaling. Real IO policy entries verify the OEM app types (69936/69940); missing or mismatched profile fails. Normal framework sample-rate negotiation requests actual 48 kHz rather than claiming false support. Other unqualified primary routes fail closed; this is not a complete telephony, microphone, raw/offload, or external audio port. PCM42 remains actual protected hostless feedback, not a synthetic stream.

The paired R17 kernel must expose genuine read-only SMEM `hw_platform`, the true matched MVM `CVD Version` 31-byte control, and the normal HAL-specific `Flame Native CORE V3 Ready` BOOL control. That last control validates a live actual normal type39 registration and completed remote transaction, not the proprietary loader's local initialized bit. No default CVD, board identity, calibration or status is fabricated. The original individual calibration file container (24/32 bytes) is read as exactly the 24-byte real payload, read-only pinned same source; unknown data rejected. No bypass of SELinux, normal UID, DSP owner, protected physical feedback, or existing amp safety gates. No automatic re-registration after loss or unknown DSP state. A true hardware/feedback/amp open must still succeed; userspace initialization, source-only tests and build success are not proof of audible output.

## Source tests

```sh
python3 tests/test-native-r17.py caf-flame-r17
python3 tests/test-native-cal.py caf-flame-r17
# Optional original local board-wide files only, not a live device or individual calibration:
python3 tests/test-native-profile.py caf-flame-r17 /path/to/authorized-offline-extracted-original-vendor
```

Tests compile production functions with host-only mocked IO. Verified: 132,073 signed packed PCM, profile selection and true readiness boundary cases; 152 actual per-unit source/session function mock cases, strict 24/32 metadata and 24-byte read only; 85 negative mixer cases, nine original board-wide file provenance checks and all twenty override positions fail closed. No proprietary ELF or physical device executed. Kernel and full vendor ext4 packaging are separate paired steps; use the repository's R17 boot verification and the controlled ordinary Android init lifecycle, not a synthetic DSP command or any vendor/persist partition write from these scripts.
