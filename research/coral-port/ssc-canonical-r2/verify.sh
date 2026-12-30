#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
: "${NDK_CC:?set NDK_CC to existing r28c aarch64-linux-android35-clang}"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT HUP INT TERM
cd "$here"
cc -std=c11 -Wall -Wextra -Werror -O2 -DHOST_TEST flame_ssc_gate.c -o "$d/gate-fixtures"
"$d/gate-fixtures"
cc -std=c11 -Wall -Wextra -Werror -O2 test_early.c -o "$d/early-fixtures"
"$d/early-fixtures"
python3 test_early_rc.py
python3 test_retarget_genfs.py
for name in flame_slpi_start flame_ssc_gate; do
 "$NDK_CC" -std=c11 -Wall -Wextra -Werror -O2 -fPIE -pie -Wl,-z,relro,-z,now "$name.c" -llog -o "$d/$name"
 readelf -h "$d/$name" | grep 'Machine:.*AArch64'
 readelf -d "$d/$name" | grep NEEDED
 sha256sum "$name.c" "$d/$name"
done

