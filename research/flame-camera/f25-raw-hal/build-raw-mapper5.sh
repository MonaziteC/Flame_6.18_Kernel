#!/bin/bash
# Official Android17 stable C Mapper and frozen API V2/V7 AIDL generation.
set -euo pipefail
: "${PUBLIC:?sparse public source root}" "${LIBCUTILS:?official libcutils include root}" "${AIDL:?official host aidl path}" "${HOST_LIBCXX:?matching host libc++ dir}" "${MAPPER_SRC:?patched provider source directory}" "${NDK_BIN:?NDK r28c bin}" "${OUT:?new output}"
sha256sum -c <<< "ef7dbae179835f556eeda07c09820d392727cc19db0e41218b9b20e348b4dfe5  $AIDL"
sha256sum -c <<< "613fd08cc473b0a3ebbe51550cf5166c1c7561af7d8562051e10910335cd35f4  $HOST_LIBCXX/libc++.so"
test ! -e "$OUT"; mkdir -p "$OUT/common/inc" "$OUT/common/src" "$OUT/graphics/inc" "$OUT/graphics/src"
common=$PUBLIC/common-aidl-v2;graphics=$PUBLIC/graphics-aidl-v7
mapfile -d '' c < <(find "$common" -name '*.aidl' -print0 | sort -z);mapfile -d '' g < <(find "$graphics" -name '*.aidl' -print0 | sort -z)
[[ ${#c[@]} = 3 && ${#g[@]} = 28 ]]; [[ $(cat "$common/.hash") = c32ddfdeb69c6e4a8a45519e6f9a39c4b66fd99f && $(cat "$graphics/.hash") = 83e58c8276ecf8c32a567b3830cd4d1c0b43bfdb ]]
export LD_LIBRARY_PATH="$HOST_LIBCXX${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
"$AIDL" --preprocess "$OUT/common/preprocessed.aidl" --structured --stability vintf -I"$common" "${c[@]}"
for f in "${c[@]}";do "$AIDL" --lang=ndk --structured --stability vintf --version 2 --hash c32ddfdeb69c6e4a8a45519e6f9a39c4b66fd99f --min_sdk_version 29 -I"$common" -h "$OUT/common/inc" -o "$OUT/common/src" "$f";done
for f in "${g[@]}";do "$AIDL" --lang=ndk --structured --stability vintf --version 7 --hash 83e58c8276ecf8c32a567b3830cd4d1c0b43bfdb --min_sdk_version 29 -p"$OUT/common/preprocessed.aidl" -I"$graphics" -h "$OUT/graphics/inc" -o "$OUT/graphics/src" "$f";done
unset LD_LIBRARY_PATH
"$NDK_BIN/aarch64-linux-android35-clang++" -std=c++20 -fPIC -fvisibility=hidden -I"$OUT/common/inc" -I"$OUT/graphics/inc" -I"$PUBLIC/binder-ndk-cpp" -I"$PUBLIC/binder-ndk-ndk" -I"$PUBLIC/binder-ndk-platform" -I"$LIBCUTILS" -I"$PUBLIC/arect" -I"$PUBLIC/mapper-stable-c/implutils/include" -I"$PUBLIC/mapper-stable-c/include" -Wall -Wextra -Werror -Wno-unused-parameter -shared -Wl,--no-undefined -Wl,-soname,libflame_mapper5.so "$MAPPER_SRC/flame_mapper5_stablec.cpp" -ldl -o "$OUT/libflame_mapper5.so"
"$NDK_BIN/llvm-strip" --strip-unneeded "$OUT/libflame_mapper5.so";sha256sum "$OUT/libflame_mapper5.so"
