set -eu
a=$1
export LD_LIBRARY_PATH="$a/sdk/usr/lib/x86_64-linux-gnu/android:$a/sdk/usr/lib/x86_64-linux-gnu:$a/sdk/usr/lib/7zip"
mkdir -p classes dex
java com.sun.tools.javac.Main -source 8 -target 8 -cp "$a/api.jar" -d classes src/*.java
java -cp "$a/r8.jar" com.android.tools.r8.D8 --lib "$a/api.jar" --min-api 30 --output dex classes/org/flame/r16/encoder/*.class
"$a/sdk/usr/bin/aapt" package -f -M src/AndroidManifest.xml -I "$a/sdk/usr/share/android-framework-res/framework-res.apk" -F unsigned.apk
(cd dex && zip -q ../unsigned.apk classes.dex)
export PASS=$(python3 -c 'import secrets;print(secrets.token_hex(16))')
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
keytool -genkeypair -alias pair -keyalg RSA -keysize 2048 -validity 365 -keystore "$tmp/local.p12" -storepass:env PASS -dname 'CN=Flame R16 Lab'
sign(){ java -cp "$a/sdk/usr/share/java/*" com.android.apksigner.ApkSignerTool "$@"; }
sign sign --ks "$tmp/local.p12" --ks-pass env:PASS --out Encoder.apk unsigned.apk
sign verify --verbose Encoder.apk
