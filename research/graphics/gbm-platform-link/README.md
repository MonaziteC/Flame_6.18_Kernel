# Dual-ABI GBM link check

Rebuild the patched Android 17 GBM source set for the MSM backend and validate both Android shared objects. This supplements the independent layout tests: it uses the platform logging/properties headers and a real, hash-checked `libcutils.so` provider, not a local replacement for `property_get`.

```sh
ANDROID_NDK_HOME=/path/to/android-ndk bash research/graphics/gbm-platform-link/build.sh /path/to/new/work
```

The Android 17 source tag is pinned by commit for minigbm, libdrm, core and logging. The 16 core sources and three GBM front-end sources use both Flame MSM layout fixes. The five-source libdrm build is linked statically, as for this AOSP Android libgbm target. The two VNDK 34 public snapshots under the Android 17 source tag are used **only as link-time reference providers** for `property_get`; they aren't packaged. The host's official NDK supplies the public Bionic/log link API.

The internal artifact contains two ELF shared libraries, the GBM exports, architecture/SONAME/DT_NEEDED evidence, build pins, notices and checksums. It is not an Android HAL or flash package. AOSP Soong product integration, the installed release’s dynamic linker namespace, real-device buffer allocation/import and presentation are not verified by this job.

## Same-release link cross-check

The ARM64 patched library was also relinked locally with the actual `libcutils.so` extracted from the official Cuttlefish Android 17 / API 37 Composer APEX (build 15660610, `CP2A.260605.016`). Its provider SHA-256 was `db3a0c2353340530ba090bc2b2e7b97a493076649b5045dd45c3dc8b4c18c0c5`. The link used the same minigbm/DRM objects, replacing only the reference provider. It produced a byte-identical ELF in the tested NDK r28c/API35 build (`f96de78fdbaa813117b3a4c05d555d5d77c64dae0c6060b19ffd6d23d1eb9493`). This validates the link dependency, not runtime loading on Flame. No Cuttlefish or VNDK runtime libraries are packaged.
