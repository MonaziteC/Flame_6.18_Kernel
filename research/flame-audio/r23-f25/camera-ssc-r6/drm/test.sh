#!/bin/bash
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "${1:?pinned AOSP libdrm checkout}"); tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
test "$(git -C "$src" rev-parse HEAD)" = 12b44e2c3b5186a7e84a5f21830b077cb8587861
git -C "$src" archive HEAD | tar xf - -C "$tmp"; cd "$tmp"

mkdir primary syscls
touch primary/card1 primary/renderD128 syscls/{card1,renderD128,renderD129,renderD130,card2,card1-DSI-1,renderD128-junk,version,uevent}
build_test() { cc "$@" -std=gnu11 -O0 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_GNU_SOURCE -DMAJOR_IN_SYSMACROS -DHAVE_VISIBILITY -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 -I. -Iandroid -Iinclude/drm xf86drm{,Mode,Hash,Random,SL}.c "$root/test-enum.c" -Wl,--wrap=opendir,--wrap=stat,--wrap=fstat,--wrap=fopen,--wrap=readlink -o test-enum; }
export ASAN_OPTIONS="detect_leaks=0:halt_on_error=1" UBSAN_OPTIONS=halt_on_error=1
build_test -DEXPECT_UNPATCHED_FAILURE
./test-enum "$PWD/primary" "$PWD/syscls"
patch -s -p1 < "$root/flame-drm-class.patch"
build_test
./test-enum "$PWD/primary" "$PWD/syscls"
