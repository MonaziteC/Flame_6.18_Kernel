#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${ANDROID_NDK_HOME:?Android NDK r28c required}"
cc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android31-clang"
"$cc" -std=c11 -D_GNU_SOURCE -O2 -fPIE -pie -Wall -Wextra -Werror -Wl,-z,now,-z,relro,--build-id=none -s motion.c -landroid -o motion
cc -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation test.c -o fixture
./fixture
cc -std=c11 -O2 -Wall -Wextra -Werror test_queue.c -o fixture_queue
./fixture_queue
sha256sum motion

