#!/usr/bin/env bash
# Link the complete upstream Android libgbm source set with the Flame MSM patches.
# This is an integration input, not a product HAL, ROM, or installable update.
set -euo pipefail
src=$(cd "$(dirname "$0")/../../.." && pwd)
work=${1:?an empty temporary directory is required}
mkdir -p "$work"
cd "$work"
work=$PWD
out="$work/evidence"
mkdir -p "$out"
ndk=${ANDROID_NDK_HOME:?set ANDROID_NDK_HOME to an installed NDK}
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
# This is a link reference, not a claim about the installed phone platform.
api=${ANDROID_LINK_API:-35}
[[ "$api" =~ ^[0-9]+$ ]]
"$bin/clang" --version > "$out/compiler.txt"
cp "$ndk/source.properties" "$out/NDK-source.properties"

fetch() {
    local path=$1 dest=$2 pin=$3
    [[ ! -e "$dest" ]] || { echo "refusing to overwrite $dest"; exit 2; }
    timeout 95 git -c http.version=HTTP/1.1 clone --quiet --depth=1 --single-branch \
      --branch android-17.0.0_r1 "https://android.googlesource.com/platform/$path" "$dest"
    test "$(git -C "$dest" rev-parse HEAD)" = "$pin"
    printf '%s %s\n' "$pin" "$path" >> "$out/SOURCES"
}
fetch external/minigbm minigbm ce79bbee67b3e2ea7abb110e1415e9ceceaa6471
fetch external/libdrm libdrm 12b44e2c3b5186a7e84a5f21830b077cb8587861
fetch system/core core 545d2487e38192a2ce25040897ced877cf6b4f53
fetch system/logging logging d35ba620451b28512f46ebb5421f783fd77968d5
git -C minigbm apply "$src/research/flame-integration/flame-scanout.patch"
git -C minigbm apply "$src/research/graphics/android17-split/0002-minigbm-msm-strict-linear.patch"
git -C minigbm diff --check HEAD
cp minigbm/LICENSE "$out/LICENSE.minigbm"
cp libdrm/LICENSE "$out/LICENSE.libdrm"
# Derive the pinned AOSP filegroup rather than silently omit a backend.
mapfile -t core_src < <(sed -n '/name: "minigbm_core_files"/,/^}/p' minigbm/Android.bp |
    sed -n 's/^ *"\([^"]*\.c\)",.*/\1/p')
test "${#core_src[@]}" -eq 16
gbm_src=("${core_src[@]}" gbm.c gbm_helpers.c minigbm_helpers.c)
mapfile -t drm_src < <(sed -n 's/^ *"\([^"]*\.c\)",.*/\1/p' libdrm/Android.sources.bp)
test "${#drm_src[@]}" -eq 5
printf '%s\n' "${gbm_src[@]}" > "$out/minigbm-sources.txt"
printf '%s\n' "${drm_src[@]}" > "$out/libdrm-sources.txt"
for abi in arm64 arm; do
    case "$abi" in
      arm64) triple=aarch64-linux-android; arch=arm64/arch-arm64-armv8-a; sum=f976440c5b82c7b30194b70b53d2c75a6bf37183929ead1b6bb4512d89b7fe8c; machine=AArch64;;
      arm) triple=armv7a-linux-androideabi; arch=arm/arch-arm-armv7-a-neon; sum=1e6e453eae15e4f60b173bc42f37598863325bbe48cf85a1a16559046cb4e2a1; machine=ARM;;
    esac
    cc="$bin/$triple$api-clang"
    b="$work/objs/$abi"
    res="$out/$abi"
    mkdir -p "$b" "$res" "$work/linkref/$abi"
    # Real, unmodified public VNDK34 provider of property_get, hash-checked.
    # Link input only: never copy the snapshot's system libraries onto a device.
    provider="$work/linkref/$abi/libcutils.so"
    curl --max-time 55 -fsSL --retry 1 \
       "https://android.googlesource.com/platform/prebuilts/vndk/v34/+/refs/tags/android-17.0.0_r1/$arch/shared/vndk-sp/libcutils.so?format=TEXT" |
       base64 -d > "$provider"
    echo "$sum  $provider" | sha256sum -c -
    "$bin/llvm-readelf" -Ws "$provider" > "$b/provider-symbols"
    grep -Eq 'GLOBAL +DEFAULT +[0-9]+ +property_get(@[^ ]+)?$' "$b/provider-symbols"
    for f in "${drm_src[@]}"; do
        "$cc" -O2 -fPIC -D_GNU_SOURCE -DMAJOR_IN_SYSMACROS -DHAVE_VISIBILITY \
           -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 -Ilibdrm -Ilibdrm/android -Ilibdrm/include/drm \
           -c "libdrm/$f" -o "$b/$f.o"
    done
    "$bin/llvm-ar" crs "$b/libdrm.a" "$b"/xf*.o
    for f in "${gbm_src[@]}"; do
        "$cc" -O2 -fPIC -D_GNU_SOURCE=1 -D_FILE_OFFSET_BITS=64 -DANDROID_API_LEVEL=37 \
            -DDRV_MSM -DHAS_DMABUF_SYSTEM_HEAP -DQCOM_DISABLE_COMPRESSED_NV12 \
            -Icore/libcutils/include -Ilogging/liblog/include -Iminigbm -Ilibdrm -Ilibdrm/include/drm \
            -c "minigbm/$f" -o "$b/$f.obj"
    done
    "$cc" -shared "$b"/*.obj "$b/libdrm.a" -L"$(dirname "$provider")" -lcutils -llog -ldl \
        -Wl,--no-undefined,-soname,libgbm.so -o "$res/libgbm.so"
    "$bin/llvm-readelf" -hWd "$res/libgbm.so" > "$res/elf.txt"
    grep -Fq "Machine:" "$res/elf.txt"
    grep -Eq "Machine: +$machine$" "$res/elf.txt"
    grep -Eq 'SONAME.*\[libgbm.so\]' "$res/elf.txt"
    grep -Eq 'NEEDED.*\[libcutils.so\]' "$res/elf.txt"
    if grep -Eq 'NEEDED.*\[(libdrm.so|libc.so.6)\]' "$res/elf.txt"; then exit 1; fi
    "$bin/llvm-nm" -a "$res/libgbm.so" > "$b/all-symbols"
    grep -Eq ' [Dd] backend_msm$' "$b/all-symbols"
    "$bin/llvm-nm" --dynamic --defined-only "$res/libgbm.so" |
      awk '/ [TW] gbm_/{print $NF}' | LC_ALL=C sort > "$res/gbm-api.txt"
    test "$(wc -l < "$res/gbm-api.txt")" -eq 44
    for fn in gbm_create_device gbm_bo_import gbm_bo_get_fd gbm_bo_create_with_modifiers; do
        grep -Fxq "$fn" "$res/gbm-api.txt"
    done
    (cd "$res"; sha256sum libgbm.so > SHA256SUMS; sha256sum -c SHA256SUMS)
done
diff -u "$out/arm/gbm-api.txt" "$out/arm64/gbm-api.txt"
printf '%s\n' 'Each architecture: 19 complete GBM/core sources, 5 static libdrm sources, 44 public GBM APIs; platform property_get linked, MSM present.' > "$out/RESULT.txt"
cat "$out/RESULT.txt"
printf '%s\n' 'REFERENCE BUILD ONLY. Do not flash, install, or replace system libraries.' \
    "NDK link API $api; AOSP Android 17 platform sources; VNDK34 libcutils link reference, not the phone runtime." \
    'Does not contain or validate IAllocator, IMapper or IComposer. No device GPU, linker namespace, display or Android boot validation.' > "$out/README.txt"
