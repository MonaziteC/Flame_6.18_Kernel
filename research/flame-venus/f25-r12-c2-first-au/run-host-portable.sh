#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
R=${FLAME_C2_BASE_ROOT:?pinned baseline C2 source headers}
[[ -f harness/fixture.h264 ]] || { echo 'Generate the exact original fixture first: python3 harness/gen_fixture.py'; exit 2; }
echo '57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd  harness/fixture.h264' | sha256sum -c -
exe="$(mktemp /tmp/c2-first-au.XXXXXXXX)"; old="$(mktemp /tmp/c2-first-au-legacy.XXXXXXXX)"; trap 'rm -f "$exe" "$old"' EXIT
flags=(-std=c++20 -O1 -g -Wall -Wextra -Werror -Wno-sign-compare -fsanitize=address,undefined -fno-omit-frame-pointer -no-pie -I tests/mock -I decoder/v4l2/include -I decoder/common/include -I "$R/common/include" -I harness)
c++ "${flags[@]}" decoder/v4l2/V4L2Decoder.cpp tests/first_au_fixture.cpp -o "$exe"
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 "$exe" harness/fixture.h264
c++ "${flags[@]}" decoder/v4l2/V4L2Decoder.cpp tests/decoder_fixture.cpp -o "$old"
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 "$old"
