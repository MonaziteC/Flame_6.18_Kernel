#!/usr/bin/env bash
# Build from a disposable copy of PixelOS libion. No device writes.
set -euo pipefail
d=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "$1")
toolchain=$(realpath "$2")/toolchains/llvm/prebuilt/linux-x86_64/bin
mkdir -p "$3"
out=$(realpath "$3")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r "$src"/{ion_legacy.c,include_legacy,kernel-headers} "$tmp/"
cd "$tmp"
mkdir log
# Public NDK equivalent of the only liblog macro used by ion_legacy.c.
cat > log/log.h <<'HEADER'
#include <android/log.h>
#define ALOGE(...) ((void)__android_log_print(ANDROID_LOG_ERROR,LOG_TAG,__VA_ARGS__))
HEADER
for version in stock patched; do
    if [[ $version == patched ]]; then git apply "$d/flame-ion.patch"; fi
    for abi in lib lib64; do
        triple=armv7a-linux-androideabi
        if [[ $abi == lib64 ]]; then triple=aarch64-linux-android; fi
        dir="$out/$version/$abi"
        mkdir -p "$dir"
        "$toolchain/${triple}29-clang" -std=gnu11 -O2 -fPIC -shared -Wall -Werror \
          -Wno-c2x-extensions -Wno-c23-extensions -Wno-unknown-warning-option \
          -D__ANDROID_VENDOR__ -I. -Iinclude_legacy -Ikernel-headers -include stdint.h -include stddef.h \
          ion_legacy.c -llog -Wl,-soname,libion.so,--no-undefined,-z,relro,-z,now \
          -o "$dir/libion.so"
        "$toolchain/llvm-nm" -D --defined-only "$dir/libion.so" | awk '/ T ion_/ {print $3}' | sort > "$dir/exports"
        test "$(wc -l < "$dir/exports")" -eq 13
        if [[ $version == patched ]]; then
            diff -u "$out/stock/$abi/exports" "$dir/exports"
            if cmp -s "$out/stock/$abi/libion.so" "$dir/libion.so"; then exit 1; fi
            readelf -h "$dir/libion.so" | grep Machine
            sha256sum "$dir/libion.so"
        fi
    done
done
