# F25-R13 camera core reconstruction (source-only)

This is an exact old-baseline replay and a new reproducible build of the
previously reviewed **optional physical-frame delayed-control association**
patch. It is **not** a recovered copy of the never-delivered historical
`aa688086...` binary. It does not add a camera, expose Android RAW, qualify
physical start-of-exposure or sensor latch timing, or claim Google Camera,
HDR+, Neural Core, Face Unlock, or other camera functions work on a phone.

The immutable previous libcamera v0.5.2+Flame R9/R11 core (from an authorized
local vendor image) is:

- SHA-256 `78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0`
- 1,388,312 bytes

The complete original source closure (0001..0007, raw-core,
raw-sensor-properties) was rebuilt with 109/109 true Android ARM64/API35
compiler/link steps. Two relinks, separately using rebuilt and actual
retained libcamera-base, were compared byte-for-byte to that old ELF.
Initially the only 14 differing bytes were the stale source-linker path
literal that remained unused in the dynamic string table after Meson
removed its RUNPATH tag. Reproducing that old linker argument (read from the
pinned old ELF, not binary editing) gave exact old SHA and byte equality.

The new candidate uses the *unchanged* AGC patch SHA
`1291e3190769a070637544af0cd845b2d178ff0ce9cda2cbce528f7ffe206b2e`.
Three affected C++ TUs are compiled with the original Meson compile command,
and libyaml 0.2.5's eight C TUs are rebuilt with unchanged original source
and flags. Only compile-time diagnostic path spelling changes for those TUs
(libcamera and libyaml `__FILE__`). The final inert linker string uses a
canonical vendor path, but the active `DT_RUNPATH` and `DT_RPATH` entries are
removed. No runtime linker path, dependency, signed IPA, ABI or algorithm
change is introduced by path sanitation.

Two independently created output/overlay directories built and linked this
new candidate, with all three new object bytes and the new libyaml archive
identical. Each old baseline relink was byte-identical to the retained
old ELF. Each candidate was independently ABI audited; the final files
are byte-identical:

- SHA-256 `745898efb71a28d61a1c55fc154e527bee2d02253f411d5c99c58bbe23e6be44`
- 1,398,352 bytes

The receipt lists all canonical object and archive digests. The earlier
private-path research build (`2b7caba2...`, 1,398,560 bytes) is **not** the
final output, and should not substitute for it.

## Exact input dependencies

Use the repo at `bdcf68cd32c02c84356c6b2c170e9cdbec7f9c90` or descendant
preserving the exact SHA-256 checked source patches and the original
`research/flame-camera/f25-r12-physical-agc/` tree.

- [libcamera v0.5.2](https://github.com/libcamera-org/libcamera/tree/aa0a91c48ddb38c302390d5c4899cb9e093ddd24),
  upstream codeload tar SHA `cab2196b55487cfc27a1cbf0f83eb420194d280bb44cc6c88a1311ff154844d1`.
- [libyaml 0.2.5](https://github.com/yaml/libyaml/tree/0.2.5), codeload
  tar SHA `fa240dbf262be053f3898006d502d514936c818e422afdcf33921c63bed9bf2e`.
- [BoringSSL public Android16 r1 headers](https://android.googlesource.com/platform/external/boringssl/+/refs/tags/android-16.0.0_r1/src/include),
  exact git tree id `ea5fd26028dc964e2a13578d51a7e65818352d53`; downloaded
  `src/include.tar.gz` gzip envelope may vary. Complete reconstructed Git tree
  (file bytes, symlinks and modes) is checked, not an assumed archive hash.
- Android NDK r28c Linux x86_64, actual compiler Android (13624864) Clang
  19.0.1 based on r530567e LLVM revision
  `97a699bf4812a18fb657c2779f5296a4ab2694d2`, API35 AArch64. No native SDK
  or platform C++ substitute, no fake crypto or HAL.
- Meson 1.7.2, Ninja 1.13.2, Python 3.12; Jinja2 3.1.6, ply 3.11,
  PyYAML 6.0.3, MarkupSafe 3.0.4; local pkg-config, git, openssl, readelf
  and NDK LLVM binutils. Install host Python dependencies into an isolated
  environment and use that environment for both Meson commands and scripts.
- Authorized local old ELF input directory contains
  `libcamera.so`, `libcamera-base.so`, `libcrypto.so`,
  `libc++_shared.so`, `camera.msmnile.so`, `ipa_soft_simple.so`,
  `ipa_soft_simple.so.sign` extracted read-only from the known R11 vendor
  image's lib64, lib64/hw and lib64/libcamera/ipa locations as appropriate.
  Inputs are hash-pinned in the scripts; never substitute vendor files from
  a different lineage. These retained binaries and the original signing
  material must not be committed. The 294-byte public DER is obtained from
  the actual hash-pinned old core; original IPA/signature verified with
  OpenSSL. The old private key is neither read nor required. Upstream Meson
  generates a disposable local temporary key as a build dependency, but
  only the exact original public DER is embedded in the reconstructed core.
  Never distribute a generated key, test IPA or unrelated new base DSO.

## Reproduction

Run in fresh isolated directories. Use absolute paths for inputs; none of
the scripts install, flash, write vendor or operate on the device.

```sh
python3 prepare-exact-baseline.py --repo "$REPO" --work "$BASE" \
  --libcamera-tar "$LIBCAMERA_TAR" --yaml-tar "$YAML_TAR" \
  --boring-tar "$BORING_INCLUDE_TAR" --retained "$RETAINED" \
  --ndk-bin "$NDK_BIN" --ninja "$NINJA" --meson "$MESON" --jobs 4

python3 rebuild-canonical.py --build "$BASE/android" \
  --source "$BASE/src/libcamera-r9" \
  --agc "$REPO/research/flame-camera/f25-r12-physical-agc" \
  --retained "$RETAINED" --yaml-tar "$YAML_TAR" \
  --ndk-bin "$NDK_BIN" --ninja "$NINJA" --out "$OUT"

python3 audit-canonical.py \
  --old "$RETAINED/libcamera.so" --new "$OUT/libcamera.so" \
  --hal "$RETAINED/camera.msmnile.so" --ipa "$RETAINED/ipa_soft_simple.so" \
  --ipa-signature "$RETAINED/ipa_soft_simple.so.sign" \
  --public-key-cpp "$BASE/android/src/libcamera/ipa_pub_key.cpp" \
  --base "$RETAINED/libcamera-base.so" --crypto "$RETAINED/libcrypto.so" \
  --cxx "$RETAINED/libc++_shared.so"
```

The canonical build first applies the exact original AGC patch to a fresh
source overlay, checks all three object SHAs and canonical yaml archive SHA,
then independently re-links and requires exact old-core SHA before linking
the final candidate. It then enforces the final new SHA, length, original
embedded DER and absence of private source paths. The ABI audit enforces all
2702 old dynamic symbols by names/types/bindings/visibility and old
object/TLS sizes, exactly 18 additional compiled symbols, identical imports
and ordered five NEEDED entries; 94 existing HAL and 36 existing signed IPA
core imports, 68 libcamera-base, 10 libcrypto and 116 libc++_shared imports.
Existing actual IPA signature verified by OpenSSL. AArch64 Android API35
DYN, NX stack, RELRO, BIND_NOW/NOW and no RUNPATH/RPATH checked.

The AGC fixture extracts actual patched methods/push into the existing host
mock: 212,400 history cases, clamp/partial/gap/ioctl and queue failures,
ASan+UBSan passed (only LeakSanitizer disabled in restricted ptrace
environment). This does not qualify hardware. Physical-frame synchronization
remains boot-opt-in disabled by default. Do not activate with unmatched
kernel/DT/core or turn it into a runtime sysfs setting, and do not claim
optical SOE, applied control values or RAW capability. Existing audio,
camera HAL, signed IPA, image metadata, provider and all other retained
vendor files are unchanged by this camera core candidate.
