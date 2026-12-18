#!/usr/bin/env bash
# Isolated compiler feasibility check; this never installs on a device.
set -euo pipefail
if [ "$#" -ne 2 ]; then echo "Usage: $0 <NDK-r28c> <source-and-output-directory>"; exit 2; fi
D=$(realpath -- "$2")
NDK=$(realpath -- "$1")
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
c = '$bin/aarch64-linux-android35-clang'
cpp = '$bin/aarch64-linux-android35-clang++'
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
# Basic GLES driver and stub-link feasibility only; no AIDL/Gralloc5 verification.
test -x "$(command -v flex)" && test -x "$(command -v bison)"
meson setup --cross-file "$D/android-arm64.ini" --prefix "$D/mesa-prefix" --libdir lib \
  --buildtype release --wrap-mode nodownload --auto-features disabled \
  -Dplatforms=android -Dplatform-sdk-version=35 -Dandroid-stub=true \
  -Dandroid-libbacktrace=disabled -Dfreedreno-kmds=msm \
  -Dgallium-drivers=freedreno -Dvulkan-drivers= \
  -Degl=enabled -Dgles1=disabled -Dgles2=enabled -Dglx=disabled -Dgbm=disabled \
  -Dllvm=disabled -Dxmlconfig=disabled -Dshader-cache=disabled \
  "$D/mesa-out" "$D/mesa-26.1.0"
# Verify precisely what this isolated compiler setup does and does not exercise.
python3 - "$D/mesa-out/compile_commands.json" <<'PY2'
import json, pathlib, sys
names = [entry['file'] for entry in json.loads(pathlib.Path(sys.argv[1]).read_text())]
must = ('/egl/drivers/dri2/platform_android.c',
        '/gallium/drivers/freedreno/a6xx/',
        '/freedreno/drm/msm/msm_device.c')
must_not = ('/freedreno/drm/kgsl/', '/u_gralloc_imapper4_api.cpp',
            '/u_gralloc_imapper5_api.cpp')
for name in must:
    assert any(name in source for source in names), name
for name in must_not:
    assert not any(name in source for source in names), name
print('Android EGL / A6xx / MSM compile graph verified; mapper4/5 excluded')
PY2
if [ "${PREFLIGHT_ONLY:-0}" = 1 ]; then exit 0; fi
meson compile -C "$D/mesa-out" -j4
meson install -C "$D/mesa-out" --no-rebuild
# The shim libraries must never be shipped as if they were real Android libraries.
for f in libcutils libhardware liblog libnativewindow libsync; do
    test ! -e "$D/mesa-prefix/lib/$f.so"
done
for f in libEGL.so libGLESv2.so libgallium_dri.so; do
    test -f "$D/mesa-prefix/lib/$f"
    "$bin/llvm-readelf" -h -d "$D/mesa-prefix/lib/$f" | grep -E 'AArch64|NEEDED|SONAME'
done
