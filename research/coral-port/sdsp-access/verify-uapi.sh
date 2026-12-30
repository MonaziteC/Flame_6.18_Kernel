#!/bin/bash
set -euo pipefail
# Host only: check structure and ioctl contracts on the actual target ABI;
# never execute the objects on a device. Usage: script NDK SDK_CHECKOUT ACK OUT_NEW
if [[ $# != 4 || -e "$4" ]]; then exit 2; fi
src=$(cd "$(dirname "$0")" && pwd)
ndk=$(realpath "$1"); sdk=$(realpath "$2"); ack=$(realpath "$3")
cc=$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang
# The public FastRPC pin must be exactly the audited commit.
[[ $(git -C "$sdk" rev-parse HEAD) == 84e3eff90ab902b39ec07eb1b4a87d796b507fcc ]]
[[ -z $(git -C "$sdk" diff HEAD -- inc/fastrpc_ioctl.h) ]]
mkdir -p "$4"; cd "$4"
"$cc" -std=c11 -Wall -Wextra -Werror -DSDK -I"$sdk/inc" -c "$src/uapi.c" -o uapi-sdk-arm64.o
"$cc" -std=c11 -Wall -Wextra -Werror -DACK_FASTRPC_HEADER="\"$ack/include/uapi/misc/fastrpc.h\"" -c "$src/uapi.c" -o uapi-ack-arm64.o
echo 'Both AArch64 header contracts compiled; no device activity.'
