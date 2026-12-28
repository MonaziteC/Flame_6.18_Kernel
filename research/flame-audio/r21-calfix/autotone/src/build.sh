set -eu
export LD_LIBRARY_PATH="$PWD/sdk/usr/lib/x86_64-linux-gnu/android:$PWD/sdk/usr/lib/x86_64-linux-gnu:$PWD/sdk/usr/lib/7zip"
mkdir -p classes dex
java com.sun.tools.javac.Main -source 8 -target 8 -cp api.jar -d classes src/Probe.java src/Tone.java
java -cp r8.jar com.android.tools.r8.D8 --lib api.jar --min-api 30 --output dex classes/org/flame/r21/audiocheck/*.class
sdk/usr/bin/aapt package -f -M src/AndroidManifest.xml -I sdk/usr/share/android-framework-res/framework-res.apk -F unsigned.apk
(cd dex && zip -q ../unsigned.apk classes.dex)
if [ ! -f local.p12 ]; then
 keytool -genkeypair -alias test -keyalg RSA -keysize 2048 -validity 120 -keystore local.p12 -storepass "$PASS" -dname 'CN=Flame Local Test'
fi
sign(){ java -cp 'sdk/usr/share/java/*' com.android.apksigner.ApkSignerTool "$@"; }
sign sign --ks local.p12 --ks-pass env:PASS --out FlameTone.apk unsigned.apk
sign verify --verbose FlameTone.apk
sdk/usr/bin/aapt dump badging FlameTone.apk | head -7
