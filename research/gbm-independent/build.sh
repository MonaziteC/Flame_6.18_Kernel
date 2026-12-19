#!/usr/bin/env bash
set -euo pipefail
mkdir -p work evidence
cp "$NDK/source.properties" evidence/
cd work
curl -fLsS --retry 3 https://dri.freedesktop.org/libdrm/libdrm-2.4.131.tar.xz -o drm.tar.xz || curl -fsSL --retry 3 https://sources.buildroot.net/libdrm/libdrm-2.4.131.tar.xz -o drm.tar.xz
echo '45ba9983b51c896406a3d654de81d313b953b76e6391e2797073d543c5f617d5  drm.tar.xz' | sha256sum -c -
tar xf drm.tar.xz
cd ..
D=$PWD/work
bin="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
for tool in aarch64-linux-android35-clang aarch64-linux-android35-clang++ llvm-ar llvm-strip llvm-readelf; do
    test -x "$bin/$tool"
done
test -f "$D/libdrm-2.4.131/meson.build"
command -v meson && command -v ninja && command -v pkg-config
mkdir -p "$D/prefix" "$D/empty-pkgconfig"
# Ensure host pkg-config paths cannot leak glibc objects into the target.
unset PKG_CONFIG_PATH PKG_CONFIG_SYSROOT_DIR
export PKG_CONFIG_LIBDIR="$D/prefix/lib/pkgconfig:$D/empty-pkgconfig"
cat > "$D/android-arm64.ini" <<EOF
[binaries]
c = ['ccache', '$bin/aarch64-linux-android35-clang']
cpp = ['ccache', '$bin/aarch64-linux-android35-clang++']
ar = '$bin/llvm-ar'
strip = '$bin/llvm-strip'
pkg-config = '/usr/bin/pkg-config'
[built-in options]
cpp_link_args = ['-static-libstdc++']
[properties]
needs_exe_wrapper = true
pkg_config_libdir = ['$D/prefix/lib/pkgconfig', '$D/empty-pkgconfig']
[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8-a'
endian = 'little'
EOF
meson setup --cross-file "$D/android-arm64.ini" --prefix "$D/prefix" --libdir lib \
  --default-library=both --buildtype release --wrap-mode nodownload --auto-features disabled \
  -Dfreedreno=enabled -Dfreedreno-kgsl=false -Dtests=false \
  "$D/drm-out" "$D/libdrm-2.4.131"
meson compile -C "$D/drm-out" -j4
meson install -C "$D/drm-out" --no-rebuild

fetch() {
    git init -q "$D/$1"
    for attempt in 1 2 3; do
        git -C "$D/$1" -c http.version=HTTP/1.1 fetch -q --depth=1 "https://android.googlesource.com/platform/$2" "$3" && break
        sleep 2
    done
    git -C "$D/$1" checkout -q --detach "$3"
}
fetch gbm external/minigbm ce79bbee67b3e2ea7abb110e1415e9ceceaa6471
fetch core system/core 545d2487e38192a2ce25040897ced877cf6b4f53
fetch logging system/logging d35ba620451b28512f46ebb5421f783fd77968d5
p=$PWD/research/graphics/android17-split
git -C "$D/gbm" apply "$p/0002-minigbm-msm-strict-linear.patch"
bash "$p/link_bionic_gbm.sh" "$D/gbm" "$D/core/libcutils/properties.cpp" "$D/core/libcutils/include" "$D/logging/liblog/include" "$D/prefix" "$NDK" "$D/out"
mkdir -p "$D/headers"
ln -s "$D/prefix/include/libdrm" "$D/headers/drm"
exe=evidence/flame-gbm-kms
"$bin/aarch64-linux-android35-clang" -std=gnu11 -O2 -fPIE -pie -DFLAME_GBM -I"$D/headers" -I"$D/gbm" \
    research/graphics/kms_witness.c "$D"/out/*.o "$D/prefix/lib/libdrm.a" -Wl,--gc-sections,-z,defs -llog -ldl -o "$exe"
"$bin/llvm-readelf" -hlWd "$exe" > evidence/elf.txt
grep -q AArch64 evidence/elf.txt
grep -q /system/bin/linker64 evidence/elf.txt
if grep NEEDED evidence/elf.txt | grep -Ev '\[lib(c|log|dl|m)\.so\]'; then exit 1; fi
cp "$D/out/libgbm-elf-audit.txt" evidence/
(cd evidence && sha256sum flame-gbm-kms > SHA256SUMS)
