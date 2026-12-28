#!/bin/bash
set -eu
N=$PWD/android-ndk-r28c/toolchains/llvm/prebuilt/linux-x86_64
SRC=$PWD/caf
OUT=$PWD/b
mkdir -p b/obj
H=$PWD/headers
incs=(-Iinc -I$H/system_media/audio_effects/include -I$H/hardware_libhardware/include_vendor -I$H/hardware_libhardware/include_all -I$H/system_core/libcutils/include -I$H/system_logging/liblog/include -I$H/system_media/audio/include -I$H/system_media/audio_utils/include -I$H/system_route/include -I$H/system_core/libutils/include -I$H/external_tinyalsa/include -I$H/external_tinycompress/include -I$H/external_expat/lib -I$H/system_media/audio_route/include -I$H/system_core/libsystem/include -I$H/system_core/libprocessgroup/include)
flags=( -D_GNU_SOURCE -DPLATFORM_MSMNILE -DHW_VARIANTS_ENABLED -DMAX_TARGET_SPECIFIC_CHANNEL_CNT=4 -DINCALL_STEREO_CAPTURE_ENABLED -DSOUND_TRIGGER_PLATFORM_NAME=msmnile -DINSTANCE_ID_ENABLED -D__ANDROID_VENDOR__ -fPIC -O2 -Werror -Wno-error=deprecated-declarations )
c_src=(acdb.c audio_extn/audio_extn.c audio_hw.c audio_extn/compress_in.c voice_extn/compress_voip.c audio_extn/device_utils.c audio_extn/fm.c msm8974/hw_info.c audio_extn/keep_alive.c msm8974/platform.c platform_info.c audio_extn/source_track.c audio_extn/usb.c audio_extn/utils.c voice.c voice_extn/voice_extn.c flame_native_profile.c flame_native_sha256.c audio_extn/flame_native_cirrus_playback.c)
function compile() {
clang --target=armv7a-linux-androideabi35 --sysroot="$N/sysroot" -std=gnu11 "${flags[@]}" -I"$SRC/hal" -I"$SRC/hal/msm8974" -I"$SRC/hal/audio_extn" -I"$SRC/hal/voice_extn" "${incs[@]}" -c "$SRC/hal/$1" -o "$OUT/obj/$(basename "$1" .c).o"
}
if [ "$#" -gt 0 ];then c_src=("$@");fi
for f in "${c_src[@]}";do compile "$f";done
