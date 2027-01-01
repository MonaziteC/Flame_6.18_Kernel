#!/bin/sh
# Source-only R14 FTM5 hotfix. Inputs: generated R13 ext/fts, real R13 Kbuild
# output, and a fresh destination. Use the same LLVM-19 + pahole/libbpf toolchain.
set -eu
[ "$#" -eq 3 ] || { echo 'Usage: build-module.sh /path/to/r13-generated/ext/fts /prepared/r13/out /new/empty/dest' >&2; exit 2; }
src=$(realpath "$1"); k=$(realpath "$2"); me=$(CDPATH= cd "$(dirname "$0")" && pwd)
[ ! -e "$3" ]; mkdir "$3"; dst=$(realpath "$3"); mkdir "$dst/fts"
test "$(cat "$k/include/config/kernel.release")" = '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint'
(cd "$k" && printf '%s\n' 'ea81082b5f68415789db98a5077fbefeb8b4f2f89310d09a2f9e8b921c02b1a4  .config' 'd3bc088495848fe2f18660693f1ed41017e96f3bb0208f5d34dc6551747d8853  Module.symvers' | sha256sum --check --status)
(cd "$src" && sha256sum --check "$me/before.sha256" && find . -type f \( -name '*.h' -o -name '*.c' ! -name '*.mod.c' -o -name Makefile -o -name Kconfig \) -exec cp --parents {} "$dst/fts" \;)
(cd "$dst/fts" && patch --fuzz=0 -p1 < "$me/patches/ftm5-ap-pm.patch" && sha256sum --check "$me/after.sha256")
python3 "$me/tests/host_pm.py" "$dst/fts/fts.c"
make -C "$k" M="$dst/fts" ARCH=arm64 LLVM=1 LOCALVERSION=-g3dd93d5f1d92-dirty-f25-r13-joint -j3 modules
python3 "$me/tests/module_kmi.py" "$k" "$src/ftm5.ko" "$dst/fts/ftm5.ko"
