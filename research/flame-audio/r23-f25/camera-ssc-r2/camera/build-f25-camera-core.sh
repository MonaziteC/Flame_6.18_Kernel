#!/usr/bin/env bash
# Rebuild the F25 rear camera core only. Inputs are authorized original vendor
# (public IPA key/signature only), checked source & upstream public build deps.
# Never flash, write to a mounted device or disable IPA signature verification.
set -euo pipefail
W=$(cd "$(dirname "$0")" && pwd)
SRC=${SRC:?set SRC to the verified libcamera v0.5.2 + 0001..0006 source tree}
NDK=${NDK:?set NDK to NDK r28c LLVM bin directory}
V=${V:?set V to extracted known joint F25 vendor}
P=$W/prefix; mkdir -p "$P"/{lib/pkgconfig,include} "$W/yobj"
export PYTHONPATH="$W/py${PYTHONPATH:+:$PYTHONPATH}"
PATH="$W/py/bin:${NINJA_BIN:?set NINJA_BIN to the directory containing ninja}:$PATH"
echo '520855f2e5445c198d90ab582962832f05cc232cac71884e6b8158756ae98160  '$V/lib64/libcamera.so | sha256sum -c -
CC=$NDK/aarch64-linux-android35-clang
Y=$W/deps-src/yaml
for n in api dumper emitter loader parser reader scanner writer; do
  "$CC" -O2 -fPIC -I"$Y/include" -DYAML_VERSION_MAJOR=0 -DYAML_VERSION_MINOR=2 -DYAML_VERSION_PATCH=5 -DYAML_VERSION_STRING='"0.2.5"' -c "$Y/src/$n.c" -o "$W/yobj/$n.o"
done
"$NDK/llvm-ar" rcs "$P/lib/libyaml.a" "$W"/yobj/*.o
cp "$Y/include/yaml.h" "$P/include"
printf 'Name: yaml\nDescription: upstream libyaml\nVersion: 0.2.5\nCflags: -I%s/include\nLibs: %s/lib/libyaml.a\n' "$P" "$P" >"$P/lib/pkgconfig/yaml-0.1.pc"
printf 'Name: libcrypto\nDescription: retained Android ARM64 BoringSSL\nVersion: 1\nCflags: -I%s/deps-src/boring\nLibs: %s/lib64/libcrypto.so\n' "$W" "$V" >"$P/lib/pkgconfig/libcrypto.pc"
cat >"$W/ndk.ini" <<INI
[binaries]
c = '$CC'
cpp = '$NDK/aarch64-linux-android35-clang++'
ar = '$NDK/llvm-ar'
strip = '$NDK/llvm-strip'
pkg-config = '/usr/bin/pkg-config'
[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8-a'
endian = 'little'
[properties]
pkg_config_libdir = '$P/lib/pkgconfig'
INI
if ! test -f "$W/android/build.ninja"; then
  meson setup "$W/android" "$SRC" --cross-file "$W/ndk.ini" --prefix=/vendor --libdir=lib64 --buildtype release --wrap-mode=nofallback -Dandroid=disabled -Dandroid_platform=flame -Dpipelines=simple -Dipas=simple -Dudev=disabled -Dcam=disabled -Ddocumentation=disabled -Dgstreamer=disabled -Dlc-compliance=disabled -Dpycamera=disabled -Dqcam=disabled -Dtest=false -Dtracing=disabled -Dv4l2=disabled
fi
for flag in FLAME_CAMERA_ANDROID HAVE_IPA_PUBKEY HAVE_CRYPTO; do grep -qx "#define $flag 1" "$W/android/config.h"; done
# Rebuild exclusively around the SAME pinned, publicly readable verification key.
# Let Meson finish generating its temporary cpp before replacing that generated
# input with the public bytes of the shipping F25 IPA. Neither sign nor modify
# any IPA. Verification must succeed with the original signed .so and key.
ninja -C "$W/android" src/libcamera/ipa_pub_key.cpp
python3 - "$V" "$W" "$SRC" <<'PY'
from pathlib import Path
from hashlib import sha256
import sys,string
v,w,s=map(Path,sys.argv[1:]); b=(v/'lib64/libcamera.so').read_bytes()
keylen=294; h='2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6'
prefix=bytes.fromhex('30820122300d06092a864886f70d01010105000382010f00')
keys=[b[i:i+keylen] for i in range(len(b)) if b.startswith(prefix,i) and sha256(b[i:i+keylen]).hexdigest()==h]
if len(keys)!=1: raise SystemExit('bad source IPA verification public key')
(w/'ipa-F25-public.der').write_bytes(keys[0])
(w/'android/src/libcamera/ipa_pub_key.cpp').write_text(string.Template((s/'src/libcamera/ipa_pub_key.cpp.in').read_text()).substitute(ipa_key=', '.join('0x%02x'%x for x in keys[0])))
PY
openssl pkey -pubin -inform DER -in "$W/ipa-F25-public.der" -out "$W/ipa-F25-public.pem"
IPA=$V/lib64/libcamera/ipa/ipa_soft_simple.so
openssl dgst -sha256 -verify "$W/ipa-F25-public.pem" -signature "$IPA.sign" "$IPA"
target=$(ninja -C "$W/android" -t targets all | awk -F: '/^src\/libcamera\/libcamera\.so[^./:]*([.][0-9]+)*: cpp_LINKER/ { print $1; exit }' || true)
test -n "$target" || target=src/libcamera/libcamera.so
ninja -j${JOBS:-4} -C "$W/android" "$target"
mkdir -p "$W/artifact"
cp "$W/android/$target" "$W/artifact/libcamera.so"
# Use the same Meson installer helper as 'meson install' to remove build RPATH,
# but do not build/reinstall unrelated libraries or edit the input vendor.
python3 - "$W/artifact/libcamera.so" <<'PY'
from mesonbuild.scripts.depfixer import fix_rpath
import re,subprocess,sys
f=sys.argv[1]
entries=lambda:re.findall(r'\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]',subprocess.check_output(['readelf','-d',f],text=True))
tags={s.encode() for entry in entries() for s in entry.split(':')}
fix_rpath(f,tags,'','',{},False)
if entries(): raise SystemExit('unexpected DT_RUNPATH/DT_RPATH remaining')
PY
"$NDK/llvm-strip" --strip-unneeded "$W/artifact/libcamera.so"
chmod --reference="$V/lib64/libcamera.so" "$W/artifact/libcamera.so"
sha256sum "$W/artifact/libcamera.so"
