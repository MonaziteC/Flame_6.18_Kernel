#!/usr/bin/env bash
set -euo pipefail
if [ "$#" != 2 ]; then echo "Usage: $0 NDK_LLVM_PREBUILT OUTPUT" >&2; exit 2; fi
here="$(cd "$(dirname "$0")" && pwd)"
"$1/bin/aarch64-linux-android35-clang" -O2 -Wall -Wextra -Werror -fPIE -pie -o "$2" "$here/native_encode_probe.c"
readelf --wide -h "$2"
sha256sum "$2"
