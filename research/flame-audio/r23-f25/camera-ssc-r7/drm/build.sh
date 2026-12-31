#!/bin/bash
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
cd "$root"
base=$(realpath "${1:?path to exact R5 vendor/lib64/libdrm.so}")
ndk="${ANDROID_NDK_ROOT:?Android NDK r28c path}"
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
out="${2:-out}"
mkdir -p "$out"
"$bin/clang" --target=aarch64-linux-gnu -c fallback.S -o "$out/fallback.o"
"$bin/ld.lld" -nostdlib -static -T fallback.ld "$out/fallback.o" -o "$out/fallback.elf"
"$bin/llvm-objcopy" -O binary --only-section=.text "$out/fallback.elf" "$out/fallback.bin"
"$bin/llvm-objdump" -d --no-show-raw-insn "$out/fallback.elf" > "$out/fallback-disasm.txt"
python3 -B patch.py "$base" "$out/fallback.bin" "$out/fallback.elf" "$out/libdrm.so" | tee "$out/patch.json"
