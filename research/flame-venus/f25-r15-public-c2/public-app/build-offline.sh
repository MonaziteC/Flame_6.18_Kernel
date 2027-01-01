#!/bin/bash
# Actual ordinary app compile, no device action. Uses authorized SDK and synthetic fixture only.
set -euo pipefail
[[ $# == 3 ]] || { echo 'usage: SDK_DIR FIXTURE_H264 NEW_OUTPUT_DIR' >&2; exit 2; }
P=$(cd "$(dirname "$0")" && pwd); D=$(realpath "$1"); F=$(realpath "$2"); O=$(realpath -m "$3")
[[ ! -e "$O" ]] || exit 2
[[ $(sha256sum "$F" | cut -d' ' -f1) == 57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd ]]
# Exact local prior SDK tool bytes recorded before build; no network dependency.
(cd "$D"; sha256sum -c <<'HASH'
bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177  android.jar
a26ee56252adcff6752c379ae255a0ad538ebec60189e078ec6855487107637d  d8.jar
0f1c0e560f99db510a76ebc99ad5c3e68438f62e8e8617018a716ca4a589a699  aapt2
0859ed6e59d3ded7519cd6e6409c0d9ce914af0e09dadc2dce7965ee2e991852  zipalign
2defad215d7ff52968a409cde528cdaef7918b115e276b8e3378ca7a178e4180  apksigner.jar
9d4c9036e8eca07cb7cf161128c362e8e5550ede7cd7f99078d559c14a5fdf9a  libc++.so
HASH
)
umask 077;mkdir -p "$O"/{classes,dex,pkg,assets,sign};cp "$F" "$O/assets/fixture.h264"
java -m jdk.compiler/com.sun.tools.javac.Main -source 8 -target 8 -Xlint:-options -classpath "$D/android.jar" -d "$O/classes" "$P/src/org/flame/publiccodec/"*.java
mapfile -t cls < <(find "$O/classes" -name '*.class' | sort)
java -cp "$D/d8.jar" com.android.tools.r8.D8 --release --lib "$D/android.jar" --min-api 35 --output "$O/dex" "${cls[@]}"
LD_LIBRARY_PATH="$D" "$D/aapt2" link -I "$D/android.jar" --manifest "$P/AndroidManifest.xml" --min-sdk-version 35 --target-sdk-version 37 -A "$O/assets" -o "$O/pkg/base.apk"
cp "$O/dex/classes.dex" "$O/pkg/classes.dex"
(cd "$O/pkg"; python3 - <<'PY'
import zipfile
with zipfile.ZipFile('base.apk','a',zipfile.ZIP_STORED) as z:z.write('classes.dex')
PY
)
"$D/zipalign" -f -p 4 "$O/pkg/base.apk" "$O/pkg/aligned.apk"
if [[ -n "${FLAME_PUBLIC_AVC_CERT:-}" || -n "${FLAME_PUBLIC_AVC_KEY:-}" ]]; then
  : "${FLAME_PUBLIC_AVC_CERT:?}" "${FLAME_PUBLIC_AVC_KEY:?}"
  cp "$FLAME_PUBLIC_AVC_CERT" "$O/sign/testcert.pem";cp "$FLAME_PUBLIC_AVC_KEY" "$O/sign/testkey.pk8"
else
  openssl req -new -newkey rsa:2048 -x509 -nodes -keyout "$O/sign/testkey.pem" -out "$O/sign/testcert.pem" -subj '/CN=Flame Public AVC Test/' -days 3650 2>"$O/sign/openssl.log"
  openssl pkcs8 -topk8 -nocrypt -in "$O/sign/testkey.pem" -outform DER -out "$O/sign/testkey.pk8"
fi
java -jar "$D/apksigner.jar" sign --key "$O/sign/testkey.pk8" --cert "$O/sign/testcert.pem" --min-sdk-version 35 --v4-signing-enabled false --out "$O/FlamePublicAvcProof.apk" "$O/pkg/aligned.apk"
java -jar "$D/apksigner.jar" verify --verbose --print-certs "$O/FlamePublicAvcProof.apk" >"$O/signature.log"
"$D/zipalign" -c -p 4 "$O/FlamePublicAvcProof.apk"
LD_LIBRARY_PATH="$D" "$D/aapt2" dump badging "$O/FlamePublicAvcProof.apk" >"$O/badging.log"
sha256sum "$O/FlamePublicAvcProof.apk" "$O/dex/classes.dex"
