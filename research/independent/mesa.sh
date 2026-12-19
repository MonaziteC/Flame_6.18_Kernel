#!/usr/bin/env bash
set -euo pipefail
mkdir -p work evidence
cp "$NDK/source.properties" evidence/
cd work
fetch_archive() {
    local dst=$1 sha=$2 url
    shift 2
    if [[ -f $dst ]] && echo "$sha  $dst" | sha256sum -c -; then return; fi
    for url in "$@"; do
        if curl -fsSL --connect-timeout 10 --max-time 180 "$url" -o "$dst.part" &&
           echo "$sha  $dst.part" | sha256sum -c -; then
            mv "$dst.part" "$dst"
            return 0
        fi
    done
    return 1
}
fetch_archive mesa.tar.xz a5095e6dc2986c78f0cef4c5555dc803e93b6bfe5670e991f9e8bd49395bae19 \
    https://sources.buildroot.net/mesa3d/mesa-26.1.0.tar.xz https://archive.mesa3d.org/mesa-26.1.0.tar.xz
fetch_archive drm.tar.xz 45ba9983b51c896406a3d654de81d313b953b76e6391e2797073d543c5f617d5 \
    https://sources.buildroot.net/libdrm/libdrm-2.4.131.tar.xz https://dri.freedesktop.org/libdrm/libdrm-2.4.131.tar.xz
echo 'a5095e6dc2986c78f0cef4c5555dc803e93b6bfe5670e991f9e8bd49395bae19  mesa.tar.xz
45ba9983b51c896406a3d654de81d313b953b76e6391e2797073d543c5f617d5  drm.tar.xz' | sha256sum -c -
tar xf mesa.tar.xz
tar xf drm.tar.xz
cd ..
D=$PWD/work
bin="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
for tool in aarch64-linux-android35-clang aarch64-linux-android35-clang++ llvm-ar llvm-strip llvm-readelf; do
    test -x "$bin/$tool"
done
test -f "$D/mesa-26.1.0/meson.build" && test -f "$D/libdrm-2.4.131/meson.build"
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
  --buildtype release --wrap-mode nodownload --auto-features disabled \
  -Dfreedreno=enabled -Dfreedreno-kgsl=false -Dtests=false \
  "$D/drm-out" "$D/libdrm-2.4.131"
meson compile -C "$D/drm-out" -j4
meson install -C "$D/drm-out" --no-rebuild
u=$D/mesa-26.1.0/src/util/u_gralloc
cp research/independent/flame.h "$u/"
python3 - "$u/u_gralloc.c" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
a=s.index('   /* Prefer the CrOS')
b=s.index('   {.type = U_GRALLOC_TYPE_FALLBACK',a)
s=s[:a]+s[b:]
s=s.replace('static simple_mtx_t u_gralloc_mutex','#include "flame.h"\nstatic simple_mtx_t u_gralloc_mutex')
s=s.replace('         assert(u_gralloc_cache[type].u_gralloc->ops.get_buffer_basic_info);',
            '         u_gralloc_cache[type].u_gralloc->ops.get_buffer_basic_info = flame_info;')
assert '= flame_info;' in s
p.write_text(s)
PY
# Android platform imports are link-only. Do not distribute the import shims.
test -x "$(command -v flex)" && test -x "$(command -v bison)"
meson setup --cross-file "$D/android-arm64.ini" --prefix "$D/mesa-prefix" --libdir lib \
  --buildtype release --wrap-mode nodownload --auto-features disabled \
  -Dplatforms=android -Dplatform-sdk-version=35 -Dandroid-stub=true \
  -Dandroid-libbacktrace=disabled -Dfreedreno-kmds=msm \
  -Dgallium-drivers=freedreno -Dvulkan-drivers=freedreno \
  -Degl=enabled -Dgles1=enabled -Dgles2=enabled -Dglx=disabled -Dgbm=disabled \
  -Dllvm=disabled -Dxmlconfig=disabled -Dshader-cache=disabled \
  "$D/mesa-out" "$D/mesa-26.1.0"
python3 - "$D/mesa-out/compile_commands.json" <<'PY'
import json,sys
files=[e['file'] for e in json.load(open(sys.argv[1]))]
for part in ('/freedreno/vulkan/', '/freedreno/drm/msm/', '/gallium/drivers/freedreno/a6xx/', '/egl/drivers/dri2/platform_android.c'):
    assert any(part in f for f in files),part
assert not any('/freedreno/drm/kgsl/' in f for f in files)
PY
meson compile -C "$D/mesa-out" -j4 > "$D/ninja.log" 2>&1 || { grep -A9 'FAILED:' "$D/ninja.log"|head -55 || true; tail -12 "$D/ninja.log"; exit 1; }
meson install -C "$D/mesa-out" --no-rebuild
for f in libEGL.so libGLESv1_CM.so libGLESv2.so libgallium_dri.so libvulkan_freedreno.so; do
    so=$D/mesa-prefix/lib/$f
    test -s "$so"
    "$bin/llvm-readelf" -h -d --dyn-syms "$so" >evidence/$f.txt
    grep -q AArch64 evidence/$f.txt
    ! grep -Eq 'RPATH|RUNPATH|TEXTREL|libc.so.6' evidence/$f.txt || exit 1
    cp -L "$so" evidence/$f
done
grep -E ' HMI$| vk_icdGetInstanceProcAddr$' evidence/libvulkan_freedreno.so.txt
echo 'Link validation only. Flame linear RGBA only. Platform imports and device rendering unverified. Do not install.' >evidence/README.txt
(cd evidence && sha256sum *.so >SHA256SUMS)
