#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
: "${NDK_CC:?set NDK_CC to existing r28c aarch64-linux-android35-clang}"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT HUP INT TERM
cd "$here"
cc -std=c11 -Wall -Wextra -Werror -O2 -DHOST_TEST flame_ssc_gate.c -o "$d/host-fixture"
"$d/host-fixture"
"$NDK_CC" -std=c11 -Wall -Wextra -Werror -O2 -fPIE -pie -Wl,-z,relro,-z,now flame_ssc_gate.c -llog -o "$d/flame_ssc_gate"
readelf -h "$d/flame_ssc_gate" | grep 'Machine:.*AArch64'
readelf -d "$d/flame_ssc_gate" | grep NEEDED
sha256sum flame_ssc_gate.c "$d/flame_ssc_gate"

