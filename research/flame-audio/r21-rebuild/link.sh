set -eu
mkdir -p payload
sed -E '/^\s*(audio_(low_latency|streaming)_hint_(start|end)|audio_extn_hidl_init)\(\);/d' caf/hal/audio_hw.c >caf/hal/audio_hw_rebuild.c
bash cc.sh audio_hw_rebuild.c
N=$PWD/android-ndk-r28c/toolchains/llvm/prebuilt/linux-x86_64
V=$PWD/vendor/lib
B=$N/sysroot/usr/lib/arm-linux-androideabi/35
function link_hal() {
 local so=$1;shift
 ld.lld -shared -soname "$so" --no-undefined -z relro -z now -z noexecstack -z max-page-size=16384 --build-id=sha1 --hash-style=both "$B/crtbegin_so.o" "$@" -L"$V" -L"$B" -llog -ldl -lm -lc "$N"/lib/clang/19/lib/linux/libclang_rt.builtins-arm-android.a "$B/crtend_so.o" -o "payload/$so"
 llvm-strip --strip-unneeded "payload/$so"
}
link_hal libflamecirrusspkrprot.so b/obj/flame_native_cirrus_playback.o -laudioroute -ltinyalsa -lcutils
link_hal audio.primary.msmnile.so b/obj/{acdb,audio_extn,audio_hw_rebuild,compress_in,compress_voip,device_utils,fm,hw_info,keep_alive,platform,platform_info,source_track,usb,utils,voice,voice_extn,flame_native_profile,flame_native_sha256}.o -laudioroute -laudioutils -lbase -lcutils -lexpat -lprocessgroup -ltinyalsa -ltinycompress -lutils -lc++
