#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT HUP INT TERM
: "${NDK_CC:?set to Android NDK r28c aarch64-linux-android35-clang}"
cd "$here"
cc -Wall -Wextra -Werror -O2 -DHOST_TEST flame_sensor_seed.c -o "$d/seed"
cc -Wall -Wextra -Werror -Wno-unused-function -O2 -DHOST_TEST -DMOUNT_TEST flame_sensor_seed.c -o "$d/mount"
cc -Wall -Wextra -Werror -Wno-unused-function -O2 -DHOST_TEST -DMETA_TEST flame_sensor_seed.c -o "$d/meta"
"$NDK_CC" -Wall -Wextra -Werror -O2 -fPIE -pie -Wl,-z,relro,-z,now flame_sensor_seed.c -o "$d/android"
python3 test_seed.py "$d/seed"
python3 test_mounts.py "$d/mount"
"$d/meta"
readelf -h "$d/android" | grep 'Machine:.*AArch64'
