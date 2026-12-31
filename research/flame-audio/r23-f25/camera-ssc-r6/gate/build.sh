#!/bin/sh
# NDK r28c; run in this directory. Never flashes, writes an image or calls ADB.
set -eu
: "${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME to the Android NDK r28c directory.}"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*28\.2\.13676358[[:space:]]*$' "$ANDROID_NDK_HOME/source.properties"
cc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang"
"$cc" -std=gnu11 -Oz -Wall -Werror -fPIE -pie -Wl,-z,relro,-z,now,-z,max-page-size=4096 -Wl,--build-id=sha1 -s flame_ssc_gate.c -llog -o flame_ssc_gate
