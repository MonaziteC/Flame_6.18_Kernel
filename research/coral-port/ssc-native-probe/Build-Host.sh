#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${NDK:?Set path to Android NDK r28c}"
cc -std=c11 -O2 -DHOST_FIXTURE -Werror -Wall -Wextra -Wno-unused-function -Wno-misleading-indentation flame_ssc_probe.c -lm -o host-fixture
./host-fixture
"$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang" -std=c11 -O2 -Wall -Wextra -Werror -fPIE -pie -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Wl,-z,relro,-z,now,-z,noexecstack,--build-id=sha1 flame_ssc_probe.c -lm -o flame_ssc_probe
sha256sum flame_ssc_probe
