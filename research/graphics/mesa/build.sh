#!/usr/bin/env bash
set -euo pipefail
cd "$1"
cat mesa3d/VERSION
ls mesa3d; grep -nE "android|vulkan|glapi|platform-sdk" mesa3d/meson.options || true
grep -inE 'android|freedreno|libdrm' mesa3d/meson.options mesa3d/meson.build | head -90 || true
grep -nrE 'BOARD_MESA|vulkan\.|libgallium|libglapi|libGLES' mesa3d/android* mesa3d/Android* | head -80 || true
python3 -m venv venv
source venv/bin/activate
pip install -q meson==1.7.2 ninja mako pyyaml packaging ply
ndk=$(find "$ANDROID_HOME/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
export PATH="$bin:$PATH"
mkdir -p target/lib/pkgconfig
cc=aarch64-linux-android33-clang
"$cc" -fPIC -shared -O2 -D_GNU_SOURCE -DMAJOR_IN_SYSMACROS -DHAVE_VISIBILITY -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 \
    -Ilibdrm -Ilibdrm/android -Ilibdrm/include/drm libdrm/xf86drm{,Mode,Hash,Random,SL}.c -Wl,--no-undefined,-soname,libdrm.so -llog -o target/lib/libdrm.so
version=$(grep -m1 'version:' libdrm/meson.build | cut -d"'" -f2)
cat > target/lib/pkgconfig/libdrm.pc <<PC
Name: libdrm
Description: Android 17 libdrm
Version: $version
Cflags: -I$PWD/libdrm -I$PWD/libdrm/include/drm -I$PWD/libdrm/android
Libs: -L$PWD/target/lib -ldrm
PC
cat > cross.ini <<CROSS
[binaries]
c = '$cc'
cpp = '${cc}++'
ar = 'llvm-ar'
strip = 'llvm-strip'
pkg-config = 'pkg-config'
[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'cortex-a76'
endian = 'little'
[properties]
needs_exe_wrapper = true
pkg_config_libdir = '$PWD/target/lib/pkgconfig'
CROSS
meson setup out mesa3d --cross-file cross.ini --prefix=/vendor --libdir=lib64 --buildtype=release \
  -Dplatforms=android -Dandroid-stub=true -Dplatform-sdk-version=33 -Dgallium-drivers=freedreno \
  -Dvulkan-drivers=freedreno -Dfreedreno-kmds=msm -Dllvm=disabled -Dglx=disabled -Dgbm=disabled \
  -Degl=enabled -Dgles1=enabled -Dgles2=enabled -Dopengl=false \
  -Dbuild-tests=false -Dvalgrind=disabled -Dzstd=disabled
DESTDIR="$PWD/stage" ninja -C out -j"$(nproc)" install > build.log 2>&1 || { tail -45 build.log | cut -c1-280; exit 1; }
