#!/usr/bin/env bash
set -euo pipefail
trap 'echo "failed at $LINENO"' ERR
here=$(cd "$(dirname "$0")" && pwd)
cd "$1"
cat mesa3d/VERSION
cat mesa3d/README.aosp.md | head -45
grep -rE 'name: "(vulkan\.|libgallium|libGLES|libEGL|libglapi|.*freedreno)' mesa3d --include=Android.bp | head -60 || true
sudo apt-get update -qq
sudo apt-get install -y -qq flex bison glslang-tools ccache
python3 -m venv venv
source venv/bin/activate
pip install -q meson==1.7.2 ninja mako pyyaml packaging ply
ndk=$(find "$ANDROID_HOME/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
export PATH="$bin:$PATH"
mkdir -p target/lib/pkgconfig
case "${2:-arm64}" in
    arm64) triple=aarch64-linux-android; family=aarch64; cpu=cortex-a76; lib=lib64 ;;
    arm) triple=armv7a-linux-androideabi; family=arm; cpu=armv7-a; lib=lib ;;
    *) exit 2 ;;
esac
cc=${triple}33-clang
"$cc" -fPIC -shared -O2 -D_GNU_SOURCE -DMAJOR_IN_SYSMACROS -DHAVE_VISIBILITY -DHAVE_LIBDRM_ATOMIC_PRIMITIVES=1 \
    -Ilibdrm -Ilibdrm/android -Ilibdrm/include/drm libdrm/xf86drm{,Mode,Hash,Random,SL}.c -Wl,--no-undefined,-soname,libdrm.so -llog -o target/lib/libdrm.so
version=$(grep -Em1 'version *:' libdrm/meson.build | cut -d"'" -f2)
echo "DRM version=$version"
cat > target/lib/pkgconfig/libdrm.pc <<PC
Name: libdrm
Description: Android 17 libdrm
Version: $version
Cflags: -I$PWD/libdrm -I$PWD/libdrm/include/drm -I$PWD/libdrm/android
Libs: -L$PWD/target/lib -ldrm
PC
cat > cross.ini <<CROSS
[binaries]
c = ['ccache', '$cc']
cpp = ['ccache', '${cc}++']
ar = 'llvm-ar'
strip = 'llvm-strip'
pkg-config = 'pkg-config'
[host_machine]
system = 'android'
cpu_family = '$family'
cpu = '$cpu'
endian = 'little'
[properties]
needs_exe_wrapper = true
pkg_config_libdir = '$PWD/target/lib/pkgconfig'
CROSS
cat > target/lib/pkgconfig/zlib.pc <<PC
Name: zlib
Description: Android NDK zlib
Version: $(awk '/^#define ZLIB_VERSION / {gsub(/"/,"",$3);print $3}' "$bin/../sysroot/usr/include/zlib.h")
Libs: -lz
PC
meson setup out mesa3d --cross-file cross.ini --prefix=/vendor --libdir=$lib --buildtype=release \
  -Dplatforms=android -Dandroid-stub=true -Dplatform-sdk-version=33 -Dgallium-drivers=freedreno \
  -Dvulkan-drivers=freedreno -Dfreedreno-kmds=msm -Dllvm=disabled -Dglx=disabled -Dgbm=disabled \
  -Degl=enabled -Dgles1=enabled -Dgles2=enabled -Dopengl=false \
  -Dbuild-tests=false -Dvalgrind=disabled -Dzstd=disabled
export CCACHE_BASEDIR="$PWD"
export CCACHE_MAXSIZE=750M
grep -nE 'gralloc|mapper|android.hardware' mesa3d/src/util/meson.build || true
grep -rhE 'name: ".*(gallium|GLES|EGL|glapi|freedreno|vulkan\.)' mesa3d --include=Android.bp | sort -u | tail -60 || true
DESTDIR="$PWD/stage" ninja -C out -j"$(nproc)" install > build.log 2>&1 || { grep -E 'error:|FAILED:|fatal |Error:' build.log | head -30 | cut -c1-250 || true; tail -15 build.log | cut -c1-260; exit 1; }

find stage -type f -o -type l | sort
ccache --show-stats
mkdir -p "compiled/$lib"
for path in $(find stage/vendor/"$lib" -type f -name '*.so*' | sort); do
    echo "ELF $path"
    readelf -d "$path" | grep -E 'NEEDED|SONAME|RUNPATH' || true
    llvm-nm -D --defined-only "$path" | grep -E ' (HMI|HAL_MODULE_INFO_SYM|eglGetDisplay|glDrawArrays|__driDriverGetExtensions.*|vk_icdGetInstanceProcAddr)$' || true
    case "$(basename "$path")" in
        *freedreno*|libgallium*|libEGL*|libGLES*|libglapi*|libvulkan_freedreno*) cp "$path" "compiled/$lib/" ;;
    esac
done
test -n "$(find compiled -type f -print -quit)"
cp mesa3d/LICENSE compiled/
cp out/meson-info/intro-buildoptions.json compiled/
(cd compiled; sha256sum "$lib"/* > SHA256SUMS)
