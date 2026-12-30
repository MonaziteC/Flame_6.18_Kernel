#!/bin/sh
# Android NDK r28c. User supplied NDK root. No download or device operation.
set -eu
cd "$(dirname "$0")"
: "${ANDROID_NDK_ROOT:?set ANDROID_NDK_ROOT to Android NDK r28c}"
CC="$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang"
"$CC" -Wall -Wextra -Werror -O2 -fPIE -pie flame_rear_raw.c -o flame-rear-raw
cc -Wall -Wextra -Wno-misleading-indentation -Werror -O2 test_mock.c -o test_mock
./test_mock
