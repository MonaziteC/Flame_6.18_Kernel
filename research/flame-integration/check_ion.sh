#!/usr/bin/env bash
set -euo pipefail
d=$(cd "$(dirname "$0")" && pwd)
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
cp -r "$1"/{ion_legacy.c,include_legacy,kernel-headers,Android.bp} "$t/"
cd "$t"
grep -Fq 'true: ["ion_legacy.c"]' Android.bp
grep -Fq 'file->f_mode & FMODE_WRITE' "$d/../qsee-build/flame-ion.c"
driver="$d/../qsee-build/flame-ion.c"
sed -n '/^struct flame_allocation {/,/^struct flame_region {/ { /^struct flame_region {/!p; }' "$driver" > ion_layout.inc
sed -i 's/^static_assert(/_Static_assert(/' ion_layout.inc
sed -n '/^static long ion_request(/,/^}/p' "$driver" > ion_dispatch.inc
mkdir log
echo '#define ALOGE(...) ((void)0)' > log/log.h
run_client() {
    cc -std=gnu11 -Wall -Werror -include stdint.h -include stddef.h -I. -Iinclude_legacy -Ikernel-headers \
       -I"$d/../qsee-build" "$@" ion_legacy.c "$d/test_ion_client.c" \
       -Wl,--wrap=open -Wl,--wrap=ioctl -o client
    ./client
}
run_client -D__ANDROID_VENDOR__
git apply "$d/flame-ion.patch"
run_client
run_client -D__ANDROID_VENDOR__ -DEXPECT_WRITABLE
echo 'ION model: original write mismatch reproduced, patched vendor allocation and permission denial checked'
