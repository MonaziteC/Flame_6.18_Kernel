#!/usr/bin/env bash
set -euo pipefail
case "$#" in 3) ;; *) echo 'Usage: build_app.sh OFFICIAL_SDK_INPUT_DIR STAGED_R13_APP NEW_PRIVATE_OUTPUT_DIRECTORY' >&2;exit 2;; esac
D=$(realpath "$1");P=$(realpath "$2");O=$(realpath -m "$3"); test ! -e "$O"; test ! -L "$O"; umask 077; export LC_ALL=C
(cd "$D"; sha256sum -c <<'HASH'
bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177  android.jar
0f1c0e560f99db510a76ebc99ad5c3e68438f62e8e8617018a716ca4a589a699  aapt2
0859ed6e59d3ded7519cd6e6409c0d9ce914af0e09dadc2dce7965ee2e991852  zipalign
2defad215d7ff52968a409cde528cdaef7918b115e276b8e3378ca7a178e4180  apksigner.jar
a26ee56252adcff6752c379ae255a0ad538ebec60189e078ec6855487107637d  d8.jar
9d4c9036e8eca07cb7cf161128c362e8e5550ede7cd7f99078d559c14a5fdf9a  libc++.so
HASH
)
mkdir -m 700 -p "$O"/{classes,tests,dex,pkg,sign}
J=(java -m jdk.compiler/com.sun.tools.javac.Main -source 8 -target 8 -Xlint:all -Xlint:-options)
"${J[@]}" -d "$O/tests" "$P/src/org/flame/yuvprobe/r13/YuvProof.java" "$P/test/org/flame/yuvprobe/r13/TestYuvProof.java"
java -cp "$O/tests" org.flame.yuvprobe.r13.TestYuvProof | tee "$O/host-test.log"
"${J[@]}" -classpath "$D/android.jar" -d "$O/classes" "$P"/src/org/flame/yuvprobe/r13/*.java
mapfile -t cls < <(find "$O/classes" -name '*.class' | sort)
java -cp "$D/d8.jar" com.android.tools.r8.D8 --release --lib "$D/android.jar" --min-api 35 --output "$O/dex" "${cls[@]}"
LD_LIBRARY_PATH="$D" "$D/aapt2" link -I "$D/android.jar" --manifest "$P/AndroidManifest.xml" --min-sdk-version 35 --target-sdk-version 37 -o "$O/pkg/base.apk"
python3 - "$O" <<'PY'
from pathlib import Path
import zipfile,sys
o=Path(sys.argv[1]);z=zipfile.ZipInfo('classes.dex',(2010,1,1,0,0,0))
with zipfile.ZipFile(o/'pkg/base.apk','a') as f:f.writestr(z,(o/'dex/classes.dex').read_bytes())
PY
LD_LIBRARY_PATH="$D" "$D/zipalign" -f -p 4 "$O/pkg/base.apk" "$O/pkg/aligned.apk"
openssl req -new -newkey rsa:2048 -x509 -nodes -keyout "$O/sign/testkey.pem" -out "$O/sign/testcert.pem" -subj '/CN=Flame R13 local diagnostic only/' -days 3650 2>"$O/sign/private.log"
openssl pkcs8 -topk8 -nocrypt -in "$O/sign/testkey.pem" -outform DER -out "$O/sign/testkey.pk8"
APK="$O/FlameR13YuvProof.apk"
java -jar "$D/apksigner.jar" sign --key "$O/sign/testkey.pk8" --cert "$O/sign/testcert.pem" --min-sdk-version 35 --v4-signing-enabled false --out "$APK" "$O/pkg/aligned.apk"
java -jar "$D/apksigner.jar" verify --verbose --print-certs "$APK" | tee "$O/signature.log"
LD_LIBRARY_PATH="$D" "$D/zipalign" -c -p 4 "$APK"
LD_LIBRARY_PATH="$D" "$D/aapt2" dump badging "$APK" > "$O/badging.log"
grep -Fq "package: name='org.flame.yuvprobe.r13'" "$O/badging.log"
grep -Fq "launchable-activity: name='org.flame.yuvprobe.r13.MainActivity'" "$O/badging.log"
grep -Fq "targetSdkVersion:'37'" "$O/badging.log"
grep -Fq "uses-permission: name='android.permission.CAMERA'" "$O/badging.log"
! grep -Eq "uses-permission: name='android.permission.(INTERNET|READ_EXTERNAL_STORAGE|RECORD_AUDIO|WRITE_EXTERNAL_STORAGE)'" "$O/badging.log"
(cd "$O"; sha256sum FlameR13YuvProof.apk dex/classes.dex > artifacts.sha256)
