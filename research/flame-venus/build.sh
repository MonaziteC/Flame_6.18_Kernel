#!/bin/bash
# Usage: bash build.sh ACK_SOURCE PREPARED_OUT NEW_DIRECTORY
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "$1")
out=$(realpath "$2")
work=$(realpath -m "$3")
j=drivers/media/platform/qcom/venus
test -s "$out/Module.symvers"
test -s "$out/include/generated/autoconf.h"
if grep -Eq '^CONFIG_(OF_DYNAMIC|VIDEO_QCOM_VENUS)=[ym]' "$out/.config"; then
    echo 'Expected Flame static OF kernel without built-in or modular Venus' >&2
    exit 1
fi
mkdir "$work"
mkdir -p "$work/$j"
cp "$src/$j/"*.[ch] "$src/$j/Makefile" "$work/$j/"
(cd "$work" && patch --batch --fuzz=0 -p1 < "$here/venus.patch")
python3 "$here/test.py" "$work/$j"
make -C "$src" O="$out" ARCH=arm64 LLVM=1 M="$work/$j" CONFIG_VIDEO_QCOM_VENUS=m KCFLAGS=-Werror -j"${JOBS:-8}" modules
python3 "$here/abi.py" "$out" "$work/$j"
