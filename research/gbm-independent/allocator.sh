#!/usr/bin/env bash
set -euo pipefail
D=$PWD/work
bin="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
fetch() {
    if [[ -d "$D/$1/.git" && $(git -C "$D/$1" rev-parse HEAD) == "$3" ]]; then return; fi
    git init -q "$D/$1"
    for attempt in 1 2 3; do
        git -C "$D/$1" -c http.version=HTTP/1.1 fetch -q --depth=1 "https://android.googlesource.com/platform/$2" "$3" && break
        sleep 2
    done
    git -C "$D/$1" checkout -q --detach "$3"
}

fetch interfaces hardware/interfaces 0162af698935100a590b7359581ac8b1b80693e5
fetch native frameworks/native ae266dcb706d083868578cfedce381ef44488a07
H=$D/host-aidl
mkdir -p "$H"
host() {
    curl -fsSL --retry 3 "https://android.googlesource.com/platform/$1/+/refs/tags/android-17.0.0_r1/$2?format=TEXT" | base64 -d > "$H/$3"
    echo "$4  $H/$3" | sha256sum -c -
}
host prebuilts/build-tools linux-x86/bin/aidl aidl ef7dbae179835f556eeda07c09820d392727cc19db0e41218b9b20e348b4dfe5
host prebuilts/build-tools linux-x86/lib64/libc++.so libc++.so 613fd08cc473b0a3ebbe51550cf5166c1c7561af7d8562051e10910335cd35f4
host system/tools/aidl build/hash_gen.sh hash_gen.sh e06724bf1e17a0bd6c2ef0754f034c875db6661c512029095235bd5490bf2308
chmod +x "$H/aidl" "$H/hash_gen.sh"
B=$D/native/libs/binder/ndk
LD_LIBRARY_PATH="$H" python3 research/graphics/android17-split/build_frozen_aidl.py --display "$D/interfaces" "$H/aidl" "$H/hash_gen.sh" "$NDK" "$B" "$D/abi"
cc=("$bin/aarch64-linux-android35-clang++" -std=c++20 -fvisibility=hidden -O2 -static-libstdc++ -I"$D/gbm/cros_gralloc" -I"$D/core/libcutils/include" -Wl,-z,defs)
exe=evidence/flame-allocator
"${cc[@]}" -fPIE -pie -DBINDER_STABILITY_SUPPORT -D__ANDROID_VENDOR__ \
    -I"$B"/include_{cpp,ndk,platform} -I"$D/gbm" -I"$D/prefix/include" -I"$D/prefix/include/libdrm" -I"$D/headers" \
    -I"$D"/abi/{android.hardware.common-V2,android.hardware.graphics.common-V7,android.hardware.graphics.allocator-V3}/include \
    research/gbm-independent/allocator.cpp "$D"/out/*.o -Wl,--start-group "$D"/abi/*/*.a "$D/prefix/lib/libdrm.a" -Wl,--end-group \
    -Wl,--wrap=AIBinder_markVintfStability,--gc-sections -lbinder_ndk -llog -ldl -o "$exe"
"${cc[@]}" -fPIC -shared -I"$D/interfaces/graphics/mapper/stable-c/include/android/hardware/graphics/mapper" -I"$D/native/libs/arect/include" research/qsee-build/linear.cpp -o evidence/mapper.flame-test.so
"$bin/llvm-readelf" -hlWd "$exe" > evidence/allocator-elf.txt
for token in AArch64 /system/bin/linker64 libbinder_ndk.so; do grep -F "$token" evidence/allocator-elf.txt; done
if grep -E 'TEXTREL|RPATH|RUNPATH' evidence/allocator-elf.txt; then exit 1; fi
"$bin/llvm-nm" -D evidence/mapper.flame-test.so > evidence/mapper-exports.txt
grep ' T AIMapper_loadIMapper$' evidence/mapper-exports.txt
grep ' D ANDROID_HAL_MAPPER_VERSION$' evidence/mapper-exports.txt
C=$D/abi/android.hardware.graphics.composer3-V5/include/aidl/android/hardware/graphics/composer3
python3 research/gbm-independent/methods.py "$C/IComposerClient.h" > "$D/methods.inc" || { grep 'executeCommands' "$C/IComposerClient.h"; exit 1; }
"$bin/aarch64-linux-android35-clang" -std=gnu11 -O2 -fPIE -ffunction-sections -I"$D/headers" -DFLAME_GBM -I"$D/gbm" -c research/gbm-independent/kms.c -o "$D/kms.o"
"${cc[@]}" -fPIE -pie -DBINDER_STABILITY_SUPPORT -D__ANDROID_VENDOR__ \
    -I"$B"/include_{cpp,ndk,platform} -I"$D/gbm" -I"$D/prefix/include" -I"$D/prefix/include/libdrm" -I"$D/headers" \
    -I"$D"/abi/{android.hardware.common-V2,android.hardware.graphics.common-V7,android.hardware.graphics.composer3-V5,android.hardware.drm.common-V1}/include \
    research/gbm-independent/composer.cpp -I"$D" "$D/kms.o" -Wl,--start-group "$D"/abi/*/*.a "$D/prefix/lib/libdrm.a" -Wl,--end-group \
    -Wl,--wrap=AIBinder_markVintfStability,--gc-sections -lbinder_ndk -llog -ldl -o evidence/flame-composer

"$bin/llvm-readelf" -hlWd evidence/flame-composer > evidence/composer-elf.txt
grep -F libbinder_ndk.so evidence/composer-elf.txt
echo 'Engineering only. Linear RGBA subset. Staged vendor files only. Product policy, GPU and device integration unverified. Not a boot image.' > evidence/README
(cd evidence && sha256sum flame-composer flame-allocator mapper.flame-test.so >> SHA256SUMS)

g++ -std=c++17 -I"$D/gbm/cros_gralloc" -I"$D/core/libcutils/include" research/gbm-independent/import-test.cpp -o "$D/import-test"
"$D/import-test"
bash research/gbm-independent/stage.sh
