#!/usr/bin/env bash
# Source-only diagnostic build. No ADB/device/system changes or installation.
set -euo pipefail
[[ $# == 3 ]] || { echo "usage: $0 OFFICIAL_SDK_DEPS_DIR R8_JAR NEW_OUTPUT_DIR" >&2; exit 2; }
P=$(cd "$(dirname "$0")" && pwd)
D=$(realpath "$1"); R=$(realpath "$2"); O=$(realpath -m "$3")
[[ ! -e "$O" ]] || { echo "output must not exist" >&2; exit 2; }
(cd "$D"; sha256sum -c <<'HASH'
4f3d35e16d20fda03abdc7f81b49ab50010742fb5effc51b821b4b9646697ead  android.jar
3f7b9e7b6568c08aea46dac795a66af6b98d9dbb959b6282149c434e4d210df8  aapt2
2f5ebdded1fe910913926ac486c4cf3eef9874c6a7a1d1480875c9375a478ca4  zipalign
8b1c3da45925931bc8fdd075d328cd0618e97e42eedefd28eeee1fd50d36fd7a  apksigner.jar
6aa74cf44753582e5f87a0b6c70743ca1f220f750b10b89b5016339661ce3bf2  libc++.so
HASH
)
[[ "$(sha256sum "$R" | cut -d' ' -f1)" == e93ac1c06e99ae5dbdcc835bd97bae406f2b4140be3daa523ef71e5a548927fc ]]
umask 077
mkdir -p "$O"/{host,classes,dex,pkg,sign}
javac=(java -m jdk.compiler/com.sun.tools.javac.Main -source 8 -target 8 -Xlint:-options -Xlint:all)
"${javac[@]}" -d "$O/host" "$P/src/org/flame/yuvprobe/YuvProof.java" "$P/test/org/flame/yuvprobe/TestYuvProof.java"
java -cp "$O/host" org.flame.yuvprobe.TestYuvProof | tee "$O/host-test.log"
"${javac[@]}" -classpath "$D/android.jar" -d "$O/classes" "$P/src/org/flame/yuvprobe/"*.java
mapfile -t cls < <(find "$O/classes" -name '*.class' | sort)
java -cp "$R" com.android.tools.r8.D8 --release --lib "$D/android.jar" --min-api 35 --output "$O/dex" "${cls[@]}"
LD_LIBRARY_PATH="$D" "$D/aapt2" link -I "$D/android.jar" --manifest "$P/AndroidManifest.xml" --min-sdk-version 35 --target-sdk-version 37 -o "$O/pkg/base.apk"
cp "$O/dex/classes.dex" "$O/pkg/classes.dex"
(cd "$O/pkg"; python3 - <<'PY'
import zipfile
with zipfile.ZipFile('base.apk','a',zipfile.ZIP_STORED) as z:z.write('classes.dex')
PY
)
"$D/zipalign" -f -p 4 "$O/pkg/base.apk" "$O/pkg/aligned.apk"
# Reuse the previous locally generated disposable signer for this exact
# package so an installed R11 diagnostic can be normally updated. Never
# publish the key or assume a different user application signature.
if [[ -n "${FLAME_YUV_TEST_CERT:-}" || -n "${FLAME_YUV_TEST_KEY:-}" ]]; then
    : "${FLAME_YUV_TEST_CERT:?}" "${FLAME_YUV_TEST_KEY:?}"
    [[ "$(openssl x509 -in "$FLAME_YUV_TEST_CERT" -outform DER | sha256sum | cut -d' ' -f1)" == ecf957f73f4f4e46713506d57dfedf68a5db20874883be4e0016f5cfd982d8ea ]]
    cp "$FLAME_YUV_TEST_CERT" "$O/sign/testcert.pem"
    cp "$FLAME_YUV_TEST_KEY" "$O/sign/testkey.pk8"
else
    openssl req -new -newkey rsa:2048 -x509 -nodes -keyout "$O/sign/testkey.pem" -out "$O/sign/testcert.pem" -subj '/CN=Flame YUV offline test/' -days 3650 2>"$O/sign/openssl.log"
    openssl pkcs8 -topk8 -nocrypt -in "$O/sign/testkey.pem" -outform DER -out "$O/sign/testkey.pk8"
fi
java -jar "$D/apksigner.jar" sign --key "$O/sign/testkey.pk8" --cert "$O/sign/testcert.pem" --min-sdk-version 35 --v4-signing-enabled false --out "$O/FlameYuvProof-offline.apk" "$O/pkg/aligned.apk"
java -jar "$D/apksigner.jar" verify --verbose --print-certs "$O/FlameYuvProof-offline.apk" | tee "$O/signature.log"
"$D/zipalign" -c -p 4 "$O/FlameYuvProof-offline.apk"
LD_LIBRARY_PATH="$D" "$D/aapt2" dump badging "$O/FlameYuvProof-offline.apk" >"$O/badging.log"
sha256sum "$O/FlameYuvProof-offline.apk" "$O/dex/classes.dex" | tee "$O/artifacts.sha256"
echo "Offline build only; do not distribute the APK/key as source-only handoff."
