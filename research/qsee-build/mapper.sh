#!/usr/bin/env bash
set -euo pipefail
mkdir -p mapper-inc/{android,cutils}
header() {
  curl -fsSL --retry 3 "https://android.googlesource.com/platform/$1/+/$2/$3?format=TEXT" |base64 -d > "mapper-inc/$4"
}
header hardware/interfaces 0162af698935100a590b7359581ac8b1b80693e5 graphics/mapper/stable-c/include/android/hardware/graphics/mapper/IMapper.h IMapper.h
header system/core 545d2487e38192a2ce25040897ced877cf6b4f53 libcutils/include/cutils/native_handle.h cutils/native_handle.h
header frameworks/native ae266dcb706d083868578cfedce381ef44488a07 libs/arect/include/android/rect.h android/rect.h
cp graphics-deps/gbm/cros_gralloc/cros_gralloc_handle.h mapper-inc/
ndk=$(find "$ANDROID_HOME/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
src=research/qsee-build/linear.cpp
"$bin/aarch64-linux-android35-clang++" -std=c++17 -O2 -fPIC -shared -fvisibility=hidden -static-libstdc++ -Wl,-z,defs -Imapper-inc "$src" -o evidence/mapper.flame-test.so
"$bin/llvm-nm" -D evidence/mapper.flame-test.so >evidence/mapper-exports.txt
grep ' T AIMapper_loadIMapper$' evidence/mapper-exports.txt
grep ' D ANDROID_HAL_MAPPER_VERSION$' evidence/mapper-exports.txt
aarch64-linux-gnu-g++ -std=c++17 -D_Nullable= -D_Nonnull= -D_Null_unspecified= -Imapper-inc -O2 -c research/qsee-build/roundtrip.cpp -o mapper.o
