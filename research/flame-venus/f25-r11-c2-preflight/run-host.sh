#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
base=../f25-venus-c2-mmap/upstream
exe="$(mktemp /tmp/flame-c2-preflight3.XXXXXXXX)"
trap 'rm -f "$exe"' EXIT
c++ -std=c++20 -O1 -g -Wall -Wextra -Werror -Wno-sign-compare -fsanitize=address,undefined -fno-omit-frame-pointer -no-pie -I tests/mock -I work/v4l2/include -I "$base/v4l2/include" -I "$base/common/include" work/v4l2/V4L2Decoder.cpp tests/decoder_fixture.cpp -o "$exe"
ASAN_OPTIONS=detect_leaks=0 "$exe"
