#!/usr/bin/env bash
set -euo pipefail
W=$(cd "$(dirname "$0")" && pwd)
CC=${NDK_CLANG:?set NDK_CLANG to NDK-r28c aarch64-linux-android35-clang}
"$CC" -Wall -Wextra -Werror -O2 -fPIE -pie -Wl,-z,relro,-z,now "$W/flame_sensor_seed.c" -o "$W/flame_sensor_seed"
sha256sum "$W/flame_sensor_seed"
