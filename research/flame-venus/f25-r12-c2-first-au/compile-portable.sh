#!/bin/bash
set -euo pipefail
# All roots are supplied from the independently pinned sparse Android17 build
# closure; no downloads, private paths, platform binaries or source substitutes.
: "${FLAME_C2_PLATFORM_ROOT:?pinned C2 platform/Chrome/HIDL cache}"
: "${FLAME_ABI_HEADERS_ROOT:?pinned C2 ABI audit headers}"
: "${FLAME_R11_C2_PATCHED_ROOT:?reviewed patched R11 C2 source headers}"
: "${FLAME_C2_BASE_ROOT:?pinned baseline C2 source headers}"
: "${FLAME_C2_COPY_ROOT:?pinned Android17 Codec2 and libui headers}"
: "${FLAME_ANDROID_DEPS_ROOT:?pinned Android17 clang21/C++/bionic dependencies}"
: "${FLAME_METADATA_ROOT:?pinned Android17 graphics/libhardware headers}"
: "${FLAME_NDK_LLVM_ROOT:?NDK r28c linux-x86_64 LLVM root}"
: "${FLAME_BUFFERPOOL_ROOT:?pinned bufferpool headers root}"
P="$FLAME_C2_PLATFORM_ROOT"
B="$FLAME_ABI_HEADERS_ROOT"
W="$FLAME_R11_C2_PATCHED_ROOT"
R="$FLAME_C2_BASE_ROOT"
Q="$FLAME_C2_COPY_ROOT"
D="$FLAME_ANDROID_DEPS_ROOT"
C="$FLAME_METADATA_ROOT"
N="$FLAME_NDK_LLVM_ROOT"
S=$(cd -- "$(dirname -- "$0")" && pwd)
src="${1:?source TU required}"
extra=(); if [[ $(basename "$src") == V4L2ComponentFactory.cpp ]]; then extra+=(-DFLAME_C2_LOCAL_PROOF); fi
obj="${2:?output object path required}"
"$D/clang21/clang-21" --driver-mode=g++ --target=aarch64-linux-android35 --sysroot="$N/sysroot" -resource-dir="$D/clang21/resource" -nostdinc++ -isystem "$D/minigbm-cxx21" -std=c++20 -DNDEBUG -fPIC -fno-exceptions -fno-rtti -O1 -Wall -Werror -Wno-unused-parameter -Wno-sign-compare -Wno-invalid-specialization -Wno-inconsistent-missing-override -Wno-deprecated-enum-enum-conversion -Wno-deprecated-anon-enum-enum-conversion -I"$P/minijail" -I"$FLAME_BUFFERPOOL_ROOT/include" -I"$P/c2hidl" -I"$P/c2hal-common" -I"$P/libhwbinder" -I"$P/fmq" -I"$P/fmq-base" -I"$P/gtest" -D__ANDROID_VNDK__ -DANDROID_API_LEVEL=37 \
-I"$B/c2base" -I"$B/c2mapper" -I"$B/foundation" -I"$B/media-plugin" -I"$B/c2hidl" -I"$S/gate/include" -I"$S/gate" -DFLAME_LOCAL_KERNEL_RELEASE=\"6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus\" -I"$S/decoder/v4l2/include" -I"$S/decoder/common/include" -I"$W/v4l2/include" -I"$W/components/include" -I"$R/v4l2/include" -I"$R/components/include" -I"$R/common/include" -I"$P/chrome-ref" -I"$P/generated" -I"$P/libhidl/base/include" -I"$P/libhidl/transport/include" -I"$Q/codec2-core" -I"$Q/codec2-vndk" -I"$Q/ui" -I"$Q/utils" -I"$Q/binder-utils" -I"$Q/math" -I"$Q/binder" -I"$Q/gralloctypes" -I"$C/libcutils" -I"$C/graphics-base" -I"$C/libhardware" -I"$D/src/libbase" -I"$D/src/liblog-inc" -I"$D/src/libsystem" -I"$D/src/libnativewindow" -I"$D/src/nativebase" -I"$D/src/arect" -I"$D/aidl/common/inc" -I"$D/aidl/graphics/inc" -I"$D/src/binder-ndk-cpp" -I"$D/src/binder-ndk-ndk" -I"$D/src/binder-ndk-platform" \
"${extra[@]}" -c "$src" -o "$obj"
sha256sum "$src" "$obj"
