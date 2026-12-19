# PixelOS 17 Flame StrongBox deployment audit

This offline check reads a **single matched Flame Android product output**. It does not open a connected device, execute any inspected binary, or read keys, credentials, or firmware. It is independent of the V18 kernel/boot packaging gate.

```sh
python3 probe/check-strongbox-closure.py /path/to/out/target/product/flame
python3 probe/check-strongbox-closure.py /path/to/candidate/flame \
  --reference-product-out /path/to/trusted-original/flame
```

Use Python 3.11+ and GNU `readelf`. Supply the normal `vendor/`, `system/` and applicable `system_ext/`, `odm/` directories from **the same build**. If that build uses an APEX-resident runtime, expose its already extracted files within this same root (`apex/com.android.runtime` or `system/apex/com.android.runtime`); the checker does not mount or unpack images/APEX files. For an older vendor namespace with a known configured VNDK APEX, pass `--vndk-version N` to select that one unpacked `com.android.vndk.vN` directory. Do not mix partitions from different releases to satisfy a missing file.

The expected install layout comes from the [pinned Flame vendor package](https://github.com/its-hecker/pixelos-flame-vendor/blob/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4/flame-vendor.mk) and its [StrongBox VINTF fragment](https://github.com/its-hecker/pixelos-flame-vendor/blob/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4/proprietary/vendor/etc/vintf/manifest/android.hardware.keymaster%404.1-service.citadel.xml). It checks the exact two init executable paths, HIDL `4.1/strongbox` declaration, AArch64 ELF, installed `linker64` and recursive `DT_NEEDED` names, provider SONAMEs, GNU symbol versions and exact versioned exports. The Bionic [linker64 SONAME alias](https://android.googlesource.com/platform/bionic/+/refs/heads/main/linker/Android.bp#288) is checked on the actual interpreter rather than requiring a nonexistent separate `ld-android.so` file. Absolute symlinks are interpreted inside the image root, not the host.

Without a trusted reference, this reports directory closure, not identical release bytes: same SONAME and exported ABI can still conceal a different library build. Reference mode validates both closures, requires matching resolved paths, then compares the SHA256 of every inspected file. The reference must already be trusted; the script cannot establish provenance. Neither mode reproduces live Android linker namespace rules, validates unversioned C/C++ ABI compatibility, or proves service registration or hardware readiness. An explicit ELF runpath or ambiguous files in a directory tier require separate analysis rather than an automatic pass.

Host regression (inert cross-compiled fixture ELFs are never executed):

```sh
python3 probe/test-strongbox-closure.py --clang /path/to/ndk/bin/aarch64-linux-android35-clang
```
