#!/usr/bin/env bash
# Generate the real legacy compatibility interface needed by allocator.minigbm.
# This is not the Mapper5 provider and does not replace libhidlbase.
set -euo pipefail
if [ "$#" -ne 4 ]; then
    echo "Usage: $0 <AOSP-hidl-gen> <hardware/interfaces> <system/libhidl> <out>"
    exit 2
fi
hidl=$(realpath "$1")
hw=$(realpath "$2")
hidlbase=$(realpath "$3")
out=$(realpath -m "$4")
test "$(git -C "$hw" rev-parse HEAD)" = 0162af698935100a590b7359581ac8b1b80693e5
test "$(git -C "$hidlbase" rev-parse HEAD)" = 061055fc4dad78e5d25a77d9217001794656f16b
mkdir -p "$out"
args=(-r "android.hardware:$hw" -r "android.hidl:$hidlbase/transport" -o "$out")
for v in 1.0 1.1 1.2; do
    "$hidl" -Lc++-headers "${args[@]}" "android.hardware.graphics.common@$v"
done
for lang in c++-headers c++-sources; do
    "$hidl" "-L$lang" "${args[@]}" android.hardware.graphics.mapper@4.0
done
mapper="$out/android/hardware/graphics/mapper/4.0"
for f in BnHwMapper.h BpHwMapper.h BsMapper.h IHwMapper.h IMapper.h MapperAll.cpp hwtypes.h types.cpp types.h; do
    test -s "$mapper/$f"
done
printf 'Generated %s Mapper 4 compatibility and common HIDL C++ files\n' "$(find "$out" -type f | wc -l)"
