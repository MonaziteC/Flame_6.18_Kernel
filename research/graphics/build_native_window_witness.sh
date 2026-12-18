#!/usr/bin/env bash
# Compile using Android platform SDK interface libraries. No fake runtime libs.
set -euo pipefail
[ "$#" -eq 2 ] || { echo "usage: $0 <ndk> <local-output-directory>"; exit 2; }
src=$(cd -- "$(dirname -- "$0")" && pwd)
bin="$(realpath "$1")/toolchains/llvm/prebuilt/linux-x86_64/bin"
out=$(realpath -m -- "$2")
mkdir -p "$out/lib/arm64-v8a"
so="$out/lib/arm64-v8a/libflame_window_witness.so"
"$bin/aarch64-linux-android35-clang" -std=c11 -O2 -fPIC -shared -fvisibility=hidden \
  -Wall -Wextra -Werror -Wl,--no-undefined -Wl,-soname,libflame_window_witness.so \
  "$src/native_window_witness.c" -o "$so" -landroid -llog -lEGL -lGLESv2
"$bin/llvm-readelf" -h -n -d "$so" > "$out/elf-audit.txt"
"$bin/llvm-nm" -D "$so" > "$out/symbols.txt"
grep -q 'Machine:.*AArch64' "$out/elf-audit.txt"
grep -q 'NT_ANDROID_TYPE_IDENT' "$out/elf-audit.txt"
if grep -q -E 'RUNPATH|RPATH|TEXTREL' "$out/elf-audit.txt"; then exit 1; fi
grep -q ' T ANativeActivity_onCreate$' "$out/symbols.txt"
for s in AHardwareBuffer_allocate AHardwareBuffer_lock AHardwareBuffer_unlock \
  AHardwareBuffer_release ANativeWindow_setBuffersGeometry eglCreateWindowSurface \
  eglSwapBuffers glReadPixels; do
    grep -q " U $s\$" "$out/symbols.txt"
done
cp -- "$src/NativeWindowManifest.xml" "$out/AndroidManifest.xml"
(cd -- "$out" && sha256sum lib/arm64-v8a/libflame_window_witness.so)
