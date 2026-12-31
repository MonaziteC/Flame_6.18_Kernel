#!/bin/bash
# Source-only full build, use already-reviewed patches in an independent source tree.
set -euo pipefail
: "${SRC:?merged libcamera source}" "${OUT:?new build output}" "${CROSS:?Meson ARM64 Android API35 cross file with full pkg-config dirs}" "${NDK_BIN:?NDK r28c compiler directory}" "${IPA_PUB_DER:?original public IPA verification DER}" "${IPA_SO:?authorized unchanged signed IPA}" "${IPA_SIG:?original detached signature}"
test ! -e "$OUT"
printf '%s  %s\n' 2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6 "$IPA_PUB_DER" | sha256sum -c -
meson setup "$OUT" "$SRC" --cross-file "$CROSS" --prefix=/vendor --libdir=lib64 --buildtype release --wrap-mode=nofallback -Dandroid=enabled -Dandroid_platform=flame -Dpipelines=simple -Dipas=simple -Dudev=disabled -Dcam=disabled -Ddocumentation=disabled -Dgstreamer=disabled -Dlc-compliance=disabled -Dpycamera=disabled -Dqcam=disabled -Dtest=false -Dtracing=disabled -Dv4l2=disabled
ninja -C "$OUT" src/libcamera/ipa_pub_key.cpp
python3 - "$SRC" "$OUT" "$IPA_PUB_DER" <<'PY'
from pathlib import Path
import sys,string,hashlib
s,p,key=map(Path,sys.argv[1:]);b=key.read_bytes();assert len(b)==294 and hashlib.sha256(b).hexdigest()=='2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6'
(p/'src/libcamera/ipa_pub_key.cpp').write_text(string.Template((s/'src/libcamera/ipa_pub_key.cpp.in').read_text()).substitute(ipa_key=', '.join('0x%02x'%x for x in b)))
PY
openssl pkey -pubin -inform DER -in "$IPA_PUB_DER" -out "$OUT/ipa-original-public.pem"
openssl dgst -sha256 -verify "$OUT/ipa-original-public.pem" -signature "$IPA_SIG" "$IPA_SO"
ninja -j"${JOBS:-4}" -C "$OUT" src/android/libcamera-hal.so
mkdir "$OUT/release-candidates"
cp "$OUT/src/libcamera/libcamera.so" "$OUT/release-candidates/libcamera.so"
cp "$OUT/src/android/libcamera-hal.so" "$OUT/release-candidates/camera.msmnile.so"
python3 - "$OUT/release-candidates" <<'PY'
from pathlib import Path
from mesonbuild.scripts.depfixer import fix_rpath
import re,subprocess,sys
for f in Path(sys.argv[1]).glob('*.so'):
 def entries():return re.findall(r'\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]',subprocess.check_output(['readelf','-d',str(f)],text=True))
 if entries():fix_rpath(str(f),{s.encode() for entry in entries() for s in entry.split(':')},'','',{},False)
 assert not entries(),f
PY
for f in "$OUT/release-candidates/"*.so;do "$NDK_BIN/llvm-strip" --strip-unneeded "$f";sha256sum "$f";done
# Do not deploy generated private key or new unsigned IPA. Preserve original signed IPA/base library after ABI closure checks.
