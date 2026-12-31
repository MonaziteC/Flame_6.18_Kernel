#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
: "${ANDROID_NDK_HOME:?Reviewed Android NDK r28c required}"
cc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android31-clang"
"$cc" -std=c11 -D_GNU_SOURCE -O2 -fPIE -pie -Wall -Wextra -Werror -Wl,-z,now,-z,relro,--build-id=none -s motion.c -landroid -o flame-r10-motion
mkdir -p "${TMPDIR:-/tmp}/flame-r10-motion-host"
cc -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation -fsanitize=address,undefined test.c -lm -o "${TMPDIR:-/tmp}/flame-r10-motion-host/test"
ASAN_OPTIONS=detect_leaks=0 "${TMPDIR:-/tmp}/flame-r10-motion-host/test"
cc -std=c11 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined test_queue.c -o "${TMPDIR:-/tmp}/flame-r10-motion-host/test_queue"
ASAN_OPTIONS=detect_leaks=0 "${TMPDIR:-/tmp}/flame-r10-motion-host/test_queue"
sha256sum flame-r10-motion
