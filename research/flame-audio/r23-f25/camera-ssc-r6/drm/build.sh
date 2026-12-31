#!/bin/bash
set -eu -o pipefail
root=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "${1:?pinned AOSP libdrm source}")
: "${ANDROID_NDK_ROOT:?Android NDK r28c or newer}"
out="${2:-$root/out}"
mkdir -p "$out"; out=$(realpath "$out")
test "$(git -C "$src" rev-parse HEAD)" = 12b44e2c3b5186a7e84a5f21830b077cb8587861
# Build in an isolated temporary tree; an existing checkout is never modified.
r5cxx=$(realpath "${FLAME_R5_LIBCXX:?path to original R5 vendor/lib64/libc++.so (link only)}")
test "$(sha256sum "$r5cxx" | cut -d' ' -f1)" = b3f9261acf0dc87a012eb19a1d632dab5a78a0991aa3c0ff7af351b28eb38953
tmp=$(mktemp -d "$out/.src.XXXXXX"); trap 'rm -rf "$tmp"' EXIT
git -C "$src" archive HEAD | tar xf - -C "$tmp"
(cd "$tmp"; patch -s -p1 < "$root/flame-drm-class.patch")
cd "$tmp"
t="$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/bin"
"$t/aarch64-linux-android33-clang" -std=gnu11 -O2 -fPIC -shared -D_GNU_SOURCE -DMAJOR_IN_SYSMACROS -DHAVE_VISIBILITY -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fno-common -mbranch-protection=standard -mno-outline-atomics -I. -Iandroid -Iinclude/drm xf86drm{,Mode,Hash,Random,SL}.c -Wl,--no-undefined,-soname,libdrm.so,-z,relro,-z,now,-z,noexecstack,-z,max-page-size=16384 -Wl,--build-id=sha1,--no-as-needed "$r5cxx" -lc -lm -ldl -Wl,--as-needed -o "$out/libdrm.so"
"$t/llvm-strip" --strip-unneeded "$out/libdrm.so"
