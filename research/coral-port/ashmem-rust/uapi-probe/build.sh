#!/bin/sh
# Build with an existing Android NDK r28c, no downloads.
set -eu
cd "$(dirname "$0")"
: "${ANDROID_NDK_HOME:?Point ANDROID_NDK_HOME to existing r28c}"
N="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
grep -F 'Pkg.Revision = 28.2.13676358' "$ANDROID_NDK_HOME/source.properties" >/dev/null
for pair in 'a64 aarch64-linux-android30' 'a32 armv7a-linux-androideabi30'; do
  set -- $pair
  "$N/$2-clang" -std=c11 -Wall -Wextra -Werror -O2 -fstack-protector-strong -static -Wl,--strip-all probe.c -o probe-"$1"
done
sha256sum probe.c probe-a64 probe-a32
cc -std=c11 -Wall -Wextra -Werror -O2 -fstack-protector-strong probe.c -o probe-host
./probe-host --host --peer "$PWD/probe-host" --tmpfs-dir /dev/shm

