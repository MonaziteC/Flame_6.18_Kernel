set -eu
mkdir -p lib/arm64-v8a
(
. ../env.sh
SYS=$(echo ../rebuild/android-ndk*/toolchains/llvm/prebuilt/linux-*/sysroot)
clang --target=aarch64-linux-android35 --sysroot="$SYS" -O3 -fPIC -shared -nostdlib -Wl,-z,defs,-z,relro,-z,now,-z,max-page-size=16384 -o lib/arm64-v8a/libflamehd.so src/yuv.c
)
set -eu
export LD_LIBRARY_PATH="$PWD/sdk/usr/lib/x86_64-linux-gnu/android:$PWD/sdk/usr/lib/x86_64-linux-gnu:$PWD/sdk/usr/lib/7zip"
mkdir -p classes dex lib/arm64-v8a
java com.sun.tools.javac.Main -source 8 -target 8 -cp api.jar -d classes src/Main.java
java -cp r8.jar com.android.tools.r8.D8 --lib api.jar --min-api 30 --output dex classes/org/flame/flow/*.class
sdk/usr/bin/aapt package -f -M src/AndroidManifest.xml -I sdk/usr/share/android-framework-res/framework-res.apk -F unsigned.apk
(cd dex && zip -q ../unsigned.apk classes.dex)
(zip -q unsigned.apk lib/arm64-v8a/libflamehd.so)
if [ ! -f local.p12 ]; then
 keytool -genkeypair -alias test -keyalg RSA -keysize 2048 -validity 120 -keystore local.p12 -storepass "$PASS" -dname 'CN=Flame Local Test'
fi
sign(){ java -cp 'sdk/usr/share/java/*' com.android.apksigner.ApkSignerTool "$@"; }
sign sign --ks local.p12 --ks-pass env:PASS --out FlameFlow.apk unsigned.apk
sign verify --verbose FlameFlow.apk
sdk/usr/bin/aapt dump badging FlameFlow.apk | head -7
