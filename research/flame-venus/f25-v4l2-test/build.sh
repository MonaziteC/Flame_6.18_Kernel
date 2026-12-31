#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${ANDROID_NDK_HOME:?Set Android NDK r28c}"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*28\.2\.13676358[[:space:]]*$' "$ANDROID_NDK_HOME/source.properties"
CC="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang"
"$CC" -std=gnu11 -O2 -Wall -Wextra -Werror -fPIE -pie -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Wl,--no-undefined,-z,now,-z,relro,-z,noexecstack,--build-id=sha1 -s venus_probe.c -o venus_probe
cc -std=gnu11 -O2 -Wall -Wextra -Werror venus_probe.c -o venus_probe_host
./venus_probe_host --selftest fixture.h264
readelf -Whd -l venus_probe
