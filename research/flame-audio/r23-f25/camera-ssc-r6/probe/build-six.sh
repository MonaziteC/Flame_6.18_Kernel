#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${ANDROID_NDK_HOME:?Android NDK r28c required}"
cc -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation test6.c -lm -o fixture6
./fixture6
"$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android31-clang" -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation -fPIE -pie -Wl,-z,now,-z,relro,--build-id=none -s capture6.c -lm -o capture6
sha256sum capture6
