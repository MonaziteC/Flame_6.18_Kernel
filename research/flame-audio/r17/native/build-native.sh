#!/usr/bin/env bash
# Linux x86_64 host. All SDK/vendor dependencies are explicit local inputs.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
[[ $# == 2 ]] || { echo 'usage: build-native.sh PATCHED_CAF_SOURCE OUTPUT_DIR' >&2; exit 2; }
SRC=$(cd -- "$1" && pwd); mkdir -p -- "$2"; OUT=$(cd -- "$2" && pwd)
: "${NDK_LLVM:?r28c toolchains/llvm/prebuilt/linux-x86_64 required}"
: "${PLATFORM_CLANG:?Android 17 clang 22 directory required}"
: "${PLATFORM_HEADERS:?pinned Android public platform header bundle required}"
: "${AOSP_COMPAT_INCLUDE:?pinned public compatibility header bundle required}"
: "${POWER_GENERATED_INCLUDE:?official VINTF power AIDL/HIDL generated include root required}"
: "${VENDOR_LIB32:?authorized local original Pixel 4 32-bit vendor lib directory required}"
: "${BINDER_NDK_LINK:?official 32-bit VNDK34 LLNDK binder_ndk development import library required}"
(cd "$SRC"; sha256sum -c "$HERE/native-source.sha256")
H=$PLATFORM_HEADERS; N=$NDK_LLVM; B=$PLATFORM_CLANG; I=$AOSP_COMPAT_INCLUDE; V=$VENDOR_LIB32
mkdir -p "$OUT/obj"
flags=( -D_GNU_SOURCE -DPLATFORM_MSMNILE -DHW_VARIANTS_ENABLED -DMAX_TARGET_SPECIFIC_CHANNEL_CNT=4 -DINCALL_STEREO_CAPTURE_ENABLED -DSOUND_TRIGGER_PLATFORM_NAME=msmnile -DINSTANCE_ID_ENABLED -D__ANDROID_VENDOR__ -fPIC -O2 -Werror -Wno-error=deprecated-declarations )
common=( -I"$SRC/hal" -I"$SRC/hal/msm8974" -I"$SRC/hal/audio_extn" -I"$SRC/hal/voice_extn" -I"$I" -I"$H/libhardware-all" -I"$H/libcutils" -I"$H/liblog" -I"$H/libbase" -I"$H/libsystem" -I"$H/tinyalsa" -I"$H/libutils" -I"$H/libutils-binder" )
c_src=(acdb.c audio_extn/audio_extn.c audio_hw.c audio_extn/compress_in.c voice_extn/compress_voip.c audio_extn/device_utils.c audio_extn/fm.c msm8974/hw_info.c audio_extn/keep_alive.c msm8974/platform.c platform_info.c audio_extn/source_track.c audio_extn/usb.c audio_extn/utils.c voice.c voice_extn/voice_extn.c flame_native_profile.c flame_native_sha256.c audio_extn/flame_native_cirrus_playback.c)
for f in "${c_src[@]}"; do
 echo "compile $f"
 "$N/bin/clang" --target=armv7a-linux-androideabi35 --sysroot="$N/sysroot" -std=gnu11 "${flags[@]}" "${common[@]}" -c "$SRC/hal/$f" -o "$OUT/obj/$(basename "$f" .c).o"
done
cpp_inc=( -nostdinc++ -isystem "$H/libcxx-platform-config" -isystem "$H/libcxx-r584948" -I"$POWER_GENERATED_INCLUDE" -isystem "$I" -I"$H/binder" -I"$H/binder-ndk" -I"$H/binder-cpp" -I"$H/binder-platform" -I"$H/libbase" -I"$H/libutils" -I"$H/libutils-binder" -I"$H/libcutils" -I"$H/liblog" -I"$H/libhardware-all" -I"$H/tinyalsa" -I"$H/libsystem" -I"$SRC/hal" -I"$SRC/hal/msm8974" -I"$SRC/hal/audio_extn" -I"$SRC/hal/voice_extn" )
for f in audio_extn/audio_hidl.cpp audio_perf.cpp; do
 echo "compile $f"
 "$B/bin/clang-22" --driver-mode=g++ --target=armv7a-linux-androideabi35 --sysroot="$N/sysroot" -resource-dir="$B/lib/clang/22" -std=gnu++20 -fno-exceptions -fno-rtti "${flags[@]}" "${cpp_inc[@]}" -c "$SRC/hal/$f" -o "$OUT/obj/$(basename "$f" .cpp).o"
done
objs=(acdb audio_extn audio_hidl audio_hw audio_perf compress_in compress_voip device_utils fm hw_info keep_alive platform platform_info source_track usb utils voice voice_extn flame_native_profile flame_native_sha256)
args=(); for n in "${objs[@]}"; do args+=("$OUT/obj/$n.o"); done
"$N/bin/ld.lld" -r "${args[@]}" -o "$OUT/all.o"
libs=(); for n in android.hardware.power-V1-ndk.so android.hardware.power@1.2.so libaudioroute.so libaudioutils.so libbase.so libcutils.so libexpat.so libhidlbase.so libprocessgroup.so libtinyalsa.so libtinycompress.so libutils.so libc++.so; do libs+=("$V/$n"); done
"$N/bin/armv7a-linux-androideabi35-clang" -shared -Wl,-soname,audio.primary.msmnile.so -Wl,--no-undefined,-z,relro,-z,now,-z,noexecstack -Wl,--no-as-needed "$OUT/all.o" "${libs[@]}" "$BINDER_NDK_LINK" -llog -ldl -lm -lc -o "$OUT/audio.primary.msmnile.so"
"$N/bin/armv7a-linux-androideabi35-clang" -shared -Wl,-soname,libflamecirrusspkrprot.so -Wl,--no-undefined,-z,relro,-z,now,-z,noexecstack "$OUT/obj/flame_native_cirrus_playback.o" "$V/libaudioroute.so" "$V/libtinyalsa.so" "$V/libcutils.so" -llog -ldl -lm -lc -o "$OUT/libflamecirrusspkrprot.so"
file "$OUT/audio.primary.msmnile.so" "$OUT/libflamecirrusspkrprot.so"
sha256sum "$OUT/audio.primary.msmnile.so" "$OUT/libflamecirrusspkrprot.so"
"$N/bin/llvm-readelf" -d "$OUT/audio.primary.msmnile.so"
"$N/bin/llvm-readelf" -d "$OUT/libflamecirrusspkrprot.so"
