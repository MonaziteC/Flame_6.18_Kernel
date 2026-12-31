#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
args=(-std=c++20 -O1 -g -Wall -Wextra -Werror -Wno-sign-compare -I mock -I ../upstream/v4l2/include -I ../upstream/common/include)
c++ "${args[@]}" -fsanitize=address,undefined ../upstream/v4l2/V4L2Decoder.cpp decoder_fixture.cpp -o decoder_fixture
ASAN_OPTIONS=detect_leaks=0 ./decoder_fixture
: "${ANDROID_NDK_HOME:?Use NDK r28c}"
"$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang++" "${args[@]}" -c ../upstream/v4l2/V4L2Decoder.cpp -o decoder-aarch64-test.o
readelf -h decoder-aarch64-test.o | grep -E 'Type:|Machine:'
