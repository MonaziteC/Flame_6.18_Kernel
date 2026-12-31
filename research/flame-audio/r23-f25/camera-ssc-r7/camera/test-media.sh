#!/usr/bin/env bash
set -euo pipefail
W=$(cd "$(dirname "$0")" && pwd)
S=$(realpath "${1:?patched libcamera-0.5.2 source}")/src/android
D=$(realpath "${2:?headers from pinned Debian libyuv-dev and libjpeg62-turbo-dev}")
# Host shared libs used in validation: libyuv.so.0.0.1904, libjpeg.so.62.3.0.
gcc -std=gnu11 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -I"$D/usr/include" -I"$D/usr/include/x86_64-linux-gnu" -I"$S" -c "$S/flame_nv12_jpeg.c" -o jpeg.o
g++ -std=c++17 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -I"$D/usr/include" -I"$D/usr/include/x86_64-linux-gnu" -I"$S" "$S/flame_nv12_scale.cpp" "$W/media-fixture.cpp" jpeg.o -l:libjpeg.so.62 -l:libyuv.so.0 -o media-fixture
ASAN_OPTIONS=detect_leaks=0:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ./media-fixture
