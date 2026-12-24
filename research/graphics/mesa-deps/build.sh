#!/usr/bin/env bash
set -euo pipefail
# Internal dependency closure of the existing CI binaries. No Mesa rebuild.
# This is not a vendor image, HAL build, or installable phone package.
here="$(cd "$(dirname "$0")" && pwd)"
work="${1:?usage: build.sh TMP_DIRECTORY}"
src="$work/libdrm"
out="$work/internal-mesa-dependency-audit"
mkdir -p "$out"
ndk="${ANDROID_HOME:?ANDROID_HOME is required}/ndk/30.0.16248370"
ndk_rev="$(sed -nE 's/^Pkg.Revision[[:space:]]*=[[:space:]]*//p' "$ndk/source.properties")"
test "$ndk_rev" = 30.0.16248370
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
sysroot="$ndk/toolchains/llvm/prebuilt/linux-x86_64/sysroot"
version="$("$bin/clang" --version)"
printf '%s\n' "$version"
grep -Fq '16134705' <<<"$version"
grep -Fq 'r574158c' <<<"$version"
grep -Fq '9f872551d3c681d06fd303b36f16ed5c274735eb' <<<"$version"

# Exact original source and official NDK; fetch no other platform projects.
git -c http.version=HTTP/1.1 clone -q --depth=1 -b android-17.0.0_r1 \
    https://android.googlesource.com/platform/external/libdrm "$src"
test "$(git -C "$src" rev-parse HEAD)" = 12b44e2c3b5186a7e84a5f21830b077cb8587861
cp "$ndk/source.properties" "$out/NDK-source.properties"
printf '%s\n' "$version" >"$out/NDK-clang-version.txt"
git -C "$src" rev-parse HEAD >"$out/libdrm-revision.txt"
printf 'Original GPU artifact run: 51415198682\nNDK image: ubuntu24/20261129.29; NDK revision 30.0.16248370\nOriginal Mesa source: 875160ed32cc5bc32777fa04870a0a57ed38c987\nAPI used by original build: 33\n' >"$out/PROVENANCE.txt"
for license in COPYING NOTICE LICENSE; do
    if [[ -f "$src/$license" ]]; then cp "$src/$license" "$out/libdrm-$license"; fi
done
for license in NOTICE NOTICE.toolchain; do
    if [[ -f "$ndk/$license" ]]; then cp "$ndk/$license" "$out/NDK-$license"; fi
done

for abi in arm64 arm; do
    case "$abi" in
        arm64) triple=aarch64-linux-android; libdir=lib64; systriple=aarch64-linux-android ;;
        arm) triple=armv7a-linux-androideabi; libdir=lib; systriple=arm-linux-androideabi ;;
    esac
    input="$work/original-$abi"
    pkg="$out/$abi"
    dest="$pkg/$libdir"
    mkdir -p "$dest"
    python3 "$here/audit.py" --input-only "$input" "$abi"

    # Exactly the original standalone libdrm compilation command.
    "$bin/${triple}33-clang" -fPIC -shared -O2 -D_GNU_SOURCE -DMAJOR_IN_SYSMACROS \
        -DHAVE_VISIBILITY -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 \
        -I"$src" -I"$src/android" -I"$src/include/drm" \
        "$src"/xf86drm{,Mode,Hash,Random,SL}.c \
        -Wl,--no-undefined,-soname,libdrm.so -llog -o "$dest/libdrm.so"
    # The actual runtime from the exact NDK, not a generated or symbol-only lib.
    runtime="$sysroot/usr/lib/$systriple/libc++_shared.so"
    test -s "$runtime"
    cp -L "$runtime" "$dest/libc++_shared.so"

    python3 "$here/audit.py" "$input" "$abi" "$dest" "$pkg/ELF-closure.json"
    cp "$input/$libdir/"*.so "$dest/"
    cp "$input/SHA256SUMS" "$pkg/ORIGINAL-SHA256SUMS"
    cp "$input/LICENSE" "$pkg/Mesa-LICENSE"
    cp "$input/intro-buildoptions.json" "$pkg/"
    (cd "$pkg"; sha256sum "$libdir/"*.so >SHA256SUMS; sha256sum -c SHA256SUMS)
done
cat >"$out/README.txt" <<'TXT'
INTERNAL GRAPHICS LINK-DEPENDENCY EVIDENCE ONLY. DO NOT INSTALL.
Original GPU CI binaries are unchanged. The two additional libraries were
built or taken from the exact matching public source and official NDK.
ELF-closure.json records the actual local symbol bindings and symbol version
requirements. Device platform shared libraries and the original phone linker
namespace have not been verified. This is NOT a full graphics HAL, vendor
partition or boot/flash package, and does not prove on-device compatibility.
TXT
