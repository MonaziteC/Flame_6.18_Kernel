#!/usr/bin/env bash
set -euo pipefail
W=$(cd "$(dirname "$0")" && pwd); cd "$W"; X=$W/libcamera-0.5.2
: "${NINJA_BIN:?}" "${SOURCE_TEST:?path to existing libcamera-integrity-followup/test_raw10_debayer.cpp}"
export PYTHONPATH=$W/py PATH="$W/py/bin:$NINJA_BIN:$PATH" PKG_CONFIG_PATH="$W/hprefix/lib/pkgconfig"
mkdir -p hprefix/{include,lib/pkgconfig} hyobj
for f in api dumper emitter loader parser reader scanner writer; do
 gcc -O2 -fPIC -Ideps-src/yaml/include -DYAML_VERSION_MAJOR=0 -DYAML_VERSION_MINOR=2 -DYAML_VERSION_PATCH=5 -DYAML_VERSION_STRING='"0.2.5"' -c deps-src/yaml/src/$f.c -o hyobj/$f.o
done
ar rcs hprefix/lib/libyaml.a hyobj/*.o; cp deps-src/yaml/include/yaml.h hprefix/include
sed 's@/prefix/@/hprefix/@g' prefix/lib/pkgconfig/yaml-0.1.pc > hprefix/lib/pkgconfig/yaml-0.1.pc
if ! test -f host/build.ninja; then
 meson setup host "$X" --buildtype release -Dandroid=disabled -Dandroid_platform=flame -Dpipelines=simple -Dipas=simple -Dudev=disabled -Dcam=disabled -Ddocumentation=disabled -Dgstreamer=disabled -Dlc-compliance=disabled -Dpycamera=disabled -Dqcam=disabled -Dtest=false -Dtracing=disabled -Dv4l2=disabled
fi
target=$(ninja -C host -t targets all|awk -F: '/^src\/libcamera\/libcamera\.so([.][0-9]+)*: cpp_LINKER/ {print $1;exit}' || true)
test -n "$target"
ninja -C host -j"${JOBS:-3}" "$target"
python3 "$W/extend-host-framesize-test.py" "$SOURCE_TEST" "$W/host-frame-test.cpp"
# Use actual build objects directly so internal symbols and the ioctl wrapper
# reach the implementation, not a copy of the production math.
c++ -std=c++17 -O2 -DLIBCAMERA_BASE_PRIVATE -include host/config.h -I"$X/include" -Ihost/include -I"$X/src/libcamera/software_isp" -I"$X/src/libcamera" "$W/host-frame-test.cpp" host/src/libcamera/libcamera.so*.p/*.o -Lhost/src/libcamera/base -Wl,-rpath,"$W/host/src/libcamera/base" -lcamera-base -Wl,--wrap=ioctl -ldl -pthread $(if grep -qx "#define HAVE_GNUTLS 1" host/config.h; then pkg-config --libs gnutls; else echo -lcrypto; fi) hprefix/lib/libyaml.a -o raw10-debayer-host
./raw10-debayer-host; ./raw10-debayer-host negative
