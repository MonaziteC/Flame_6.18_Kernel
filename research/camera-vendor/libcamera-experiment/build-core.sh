#!/usr/bin/env bash
# Reproducible isolated build of a real libcamera/SoftISP backend.
# It neither installs a camera provider nor touches any Android/device files.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NDK_BIN="${1:?usage: build-core.sh /absolute/path/to/ndk/toolchains/llvm/prebuilt/linux-x86_64/bin /new/work/dir}"
work="${2:?specify a new isolated build directory}"
NDK_BIN="$(realpath "$NDK_BIN")"
work="$(realpath -m "$work")"
[[ ! -e "$work" ]] || { echo "refusing to overwrite existing workspace" >&2; exit 2; }
[[ -x "$NDK_BIN/aarch64-linux-android35-clang" ]] || { echo "NDK API35 clang missing"; exit 2; }
mkdir -p "$work"
cd "$work"
curl -fLsS https://codeload.github.com/libcamera-org/libcamera/tar.gz/refs/tags/v0.5.2 -o libcamera-v0.5.2.tar.gz
curl -fLsS https://codeload.github.com/yaml/libyaml/tar.gz/refs/tags/0.2.5 -o libyaml-0.2.5.tar.gz
printf '%s\n' 'cab2196b55487cfc27a1cbf0f83eb420194d280bb44cc6c88a1311ff154844d1  libcamera-v0.5.2.tar.gz' 'fa240dbf262be053f3898006d502d514936c818e422afdcf33921c63bed9bf2e  libyaml-0.2.5.tar.gz' | sha256sum -c -
tar -xzf libcamera-v0.5.2.tar.gz
tar -xzf libyaml-0.2.5.tar.gz
for patch in "$here"/000[123]-libcamera-*.patch; do
  (cd libcamera-0.5.2 && git apply --check "$patch" && git apply "$patch")
done
python3 -m pip install --disable-pip-version-check --target "$work/host-tools" meson==1.7.2 ninja==1.11.1.4 Jinja2==3.1.6 ply==3.11 PyYAML==6.0.2
export PYTHONPATH="$work/host-tools"
export PATH="$work/host-tools/bin:$PATH"
build_yaml() {
   local prefix="$1" cc="$2" ar="$3" obj="$4"
   mkdir -p "$prefix/include" "$prefix/lib/pkgconfig" "$obj"
   for f in api dumper emitter loader parser reader scanner writer; do
      "$cc" -O2 -fPIC -I"$work/libyaml-0.2.5/include" -DYAML_VERSION_MAJOR=0 -DYAML_VERSION_MINOR=2 -DYAML_VERSION_PATCH=5 -DYAML_VERSION_STRING='"0.2.5"' -c "$work/libyaml-0.2.5/src/$f.c" -o "$obj/$f.o"
   done
   "$ar" rcs "$prefix/lib/libyaml.a" "$obj"/*.o
   cp "$work/libyaml-0.2.5/include/yaml.h" "$prefix/include/"
   cat > "$prefix/lib/pkgconfig/yaml-0.1.pc" <<PC
prefix=$prefix
libdir=\${prefix}/lib
includedir=\${prefix}/include
Name: LibYAML
Description: YAML parser
Version: 0.2.5
Libs: -L\${libdir} -lyaml
Cflags: -I\${includedir}
PC
}
build_yaml "$work/android-prefix" "$NDK_BIN/aarch64-linux-android35-clang" "$NDK_BIN/llvm-ar" "$work/yaml-aarch64"
cat > android-cross.ini <<CROSS
[binaries]
c = '$NDK_BIN/aarch64-linux-android35-clang'
cpp = '$NDK_BIN/aarch64-linux-android35-clang++'
ar = '$NDK_BIN/llvm-ar'
strip = '$NDK_BIN/llvm-strip'
pkg-config = '$(command -v pkg-config)'
[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8-a'
endian = 'little'
[built-in options]
cpp_link_args = ['-Wl,-z,defs']
[properties]
needs_exe_wrapper = true
pkg_config_libdir = ['$work/android-prefix/lib/pkgconfig']
CROSS
opts=(-Dandroid=disabled -Dcam=disabled -Ddocumentation=disabled -Dgstreamer=disabled -Dlc-compliance=disabled -Dpycamera=disabled -Dqcam=disabled -Dtest=false -Dtracing=disabled -Dudev=disabled -Dv4l2=disabled -Dpipelines=simple -Dipas=simple)
meson setup build-android-core libcamera-0.5.2 --cross-file android-cross.ini --buildtype release --prefix=/vendor --libdir=lib64 "${opts[@]}" | tee meson-android.log
ninja -C build-android-core -j"${JOBS:-3}" | tee build-android.log
# Host regression against the real helper/properties, not a duplicate formula.
build_yaml "$work/host-prefix" "$(command -v gcc)" "$(command -v ar)" "$work/yaml-host"
export PKG_CONFIG_LIBDIR="$work/host-prefix/lib/pkgconfig"
meson setup build-host libcamera-0.5.2 --buildtype release "${opts[@]}"
ninja -C build-host -j"${JOBS:-3}" src/libcamera/base/libcamera-base.so.0.5.2
c++ -std=c++17 -O2 -Wall -Wextra -Werror -DLIBCAMERA_BASE_PRIVATE -I"$work/libcamera-0.5.2/include" -I"$work/build-android-core/include" -I"$work/libcamera-0.5.2/src/ipa/libipa" -include "$work/build-host/config.h" "$here/test_imx363_helper.cpp" "$work/libcamera-0.5.2/src/ipa/libipa/camera_sensor_helper.cpp" "$work/libcamera-0.5.2/src/libcamera/sensor/camera_sensor_properties.cpp" -L"$work/build-host/src/libcamera/base" -Wl,-rpath,"$work/build-host/src/libcamera/base" -lcamera-base -o test_imx363_helper
./test_imx363_helper
for test in bgr_nv12 cros_layout; do
  c++ -std=c++17 -O2 -Wall -Wextra -Werror -fsanitize=undefined -I"$here/include" "$here/flame_${test}.cpp" "$here/test_flame_${test}.cpp" -o "test_${test}"
  "./test_${test}"
  "$NDK_BIN/aarch64-linux-android35-clang++" -std=c++17 -O2 -Wall -Wextra -Werror -I"$here/include" -c "$here/flame_${test}.cpp" -o "flame_${test}.arm64.o"
done
echo "Core + host regression gate completed; NOT an Android Camera3 HAL or deployment package."
