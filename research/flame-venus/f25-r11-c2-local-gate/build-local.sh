#!/bin/bash
# Source-only reproduction of the isolated local proof link (no device action).
set -euo pipefail
[[ $# == 3 ]] || { echo 'usage: build-local.sh PREVIOUS_C2_PROOF_BUILD_DIR EXACT_KERNEL_RELEASE_FILE NEW_OUTPUT_DIR'; exit 2; }
G=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$G")
T=$(realpath "$1"); K=$(realpath "$2"); L=$(realpath -m "$3")
R=$(cat "$K"); [[ "$R" == 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r11-ssc-venus ]]
P=/tmp/f25-venus-c2-platform4; B=$ROOT/f25-venus-abi-audit3/c2headers; W=$ROOT/f25-r11-c2-preflight3/work; U=$ROOT/f25-venus-c2-mmap/upstream
Q=/tmp/f25-c2-copy-platform5; D=/tmp/f25-camera-deps; C=/tmp/f25-camera-metadata/src; N=$ROOT/toolcache/android-ndk-r28c/toolchains/llvm/prebuilt/linux-x86_64
A=$T/objects/local-c2-proof.o; [[ ! -e "$L" ]]
# Previous adapter source and archives are pinned, not arbitrary binaries.
python3 - "$G/TARGET-PINS.json" "$T" "$P" "$A" "$ROOT" <<'PY'
import hashlib,json,sys
from pathlib import Path
p,t,a,h,r=map(Path,sys.argv[1:]);d=json.loads(p.read_text())
def chk(f,expected):
 assert hashlib.sha256(f.read_bytes()).hexdigest()==expected,str(f)
chk(t/'codec2-flame-disabled-r11-proof.elf',d['disabled_service_elf_sha256'])
chk(h,d['local_harness_object_sha256']);chk(r/'f25-r11-c2-local-proof1/c2_local_proof.cpp',d['local_harness_source_sha256'])
for name,sha in d['reused_real_object_sha256'].items():chk(t/'objects'/name,sha)
for name,sha in d['static_source_archives_sha256'].items():chk(a/name,sha)
for name,sha in d['vendor_direct_link_inputs_sha256'].items():chk(a/'r9-vendor-audit'/name,sha)
chk(Path('/tmp/f25-camera-metadata/lib/liblog.so'),d['system_liblog_link_input_sha256'])
PY
mkdir -p "$L"/{source/v4l2,source/components,objects}
python3 - "$T/source" "$L/source" <<'PY'
import sys,re,hashlib
from pathlib import Path
b,w=map(Path,sys.argv[1:]);pins={'v4l2/V4L2Decoder.cpp':'22d97e183f2fa472e8cbd0d62320c4f611145bc9329bc8bd24343471e74c2eea','v4l2/V4L2Device.cpp':'ea43b9485c494a90bfc866a416c68355faeb5e1a93e19a8db311a02e47925d37','components/DecodeInterface.cpp':'8a6f0ca2001206aa9d9ccb386a97e8bc06b27b0d03764a7431df444a912b49cb'}
for p,sha in pins.items():
 s=(b/p).read_bytes();assert hashlib.sha256(s).hexdigest()==sha,p
 t,n=re.subn(r'\bkVerified\b','localProofGate()',s.decode());assert n==(2 if p.endswith('V4L2Device.cpp') else 1),p
 q=w/p;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(t)
PY
compile(){
 local src=$1 obj=$2
 "$D/clang21/clang-21" --driver-mode=g++ --target=aarch64-linux-android35 --sysroot="$N/sysroot" -resource-dir="$D/clang21/resource" -nostdinc++ -isystem "$D/minigbm-cxx21" -std=c++20 -DNDEBUG -fPIC -fno-exceptions -fno-rtti -O1 -Wall -Werror -Wno-unused-parameter -Wno-sign-compare -Wno-invalid-specialization -Wno-inconsistent-missing-override -Wno-deprecated-enum-enum-conversion -Wno-deprecated-anon-enum-enum-conversion -I"$P/minijail" -I/tmp/f25-c2-bufferpool6/include -I"$P/c2hidl" -I"$P/c2hal-common" -I"$P/libhwbinder" -I"$P/fmq" -I"$P/fmq-base" -I"$P/gtest" -D__ANDROID_VNDK__ -DANDROID_API_LEVEL=37 \
 -I"$B/c2base" -I"$B/c2mapper" -I"$B/foundation" -I"$B/media-plugin" -I"$B/c2hidl" -I"$G/include" -I"$G" "-DFLAME_LOCAL_KERNEL_RELEASE=\"$R\"" -I"$W/v4l2/include" -I"$W/components/include" -I"$U/v4l2/include" -I"$U/components/include" -I"$U/common/include" -I"$P/chrome-ref" -I"$P/generated" -I"$P/libhidl/base/include" -I"$P/libhidl/transport/include" -I"$Q/codec2-core" -I"$Q/codec2-vndk" -I"$Q/ui" -I"$Q/utils" -I"$Q/binder-utils" -I"$Q/math" -I"$Q/binder" -I"$Q/gralloctypes" -I"$C/libcutils" -I"$C/graphics-base" -I"$C/libhardware" -I"$D/src/libbase" -I"$D/src/liblog-inc" -I"$D/src/libsystem" -I"$D/src/libnativewindow" -I"$D/src/nativebase" -I"$D/src/arect" -I"$D/aidl/common/inc" -I"$D/aidl/graphics/inc" -I"$D/src/binder-ndk-cpp" -I"$D/src/binder-ndk-ndk" -I"$D/src/binder-ndk-platform" \
 -c "$src" -o "$obj"
 sha256sum "$src" "$obj"
}
for f in v4l2/V4L2Decoder.cpp v4l2/V4L2Device.cpp components/DecodeInterface.cpp; do compile "$L/source/$f" "$L/objects/$(basename "$f" .cpp).o"; done
compile "$G/FlameC2LocalGate.cpp" "$L/objects/FlameC2LocalGate.o"
obj=(); for f in V4L2ComponentCommon V4L2ComponentStore V4L2DecodeComponent V4L2DevicePoller VideoDecoder VideoFramePool ComponentStore DecodeComponent V4L2ComponentFactory Common Fourcc H264 H264NalParser HEVCNalParser NalParser VideoPixelFormat VideoTypes VideoFrame; do obj+=("$T/objects/$f.o"); done
obj+=("$L/objects/V4L2Decoder.o" "$L/objects/V4L2Device.o" "$L/objects/DecodeInterface.o" "$L/objects/FlameC2LocalGate.o" "$A")
[[ ${#obj[@]} -eq 23 ]]; O="$L/flame_c2_probe"; [[ ! -e "$O" ]]
"$N/bin/aarch64-linux-android35-clang++" -nostdlib++ -pie -Wl,-z,defs,--no-undefined,--as-needed,-z,relro,-z,now,-z,noexecstack,--allow-shlib-undefined,--gc-sections,--exclude-libs,ALL -Wl,-Map,"$L/link.map" -o "$O" "${obj[@]}" -Wl,--start-group "$P/libflame-chrome-source.a" "$P/libflame-event-source.a" "$P/libflame-b64-source.a" -Wl,--end-group "$P/r9-vendor-audit/"*.so /tmp/f25-camera-metadata/lib/liblog.so -ldl -lm -lc
readelf -Wh "$O" | grep -E 'Type:|Machine:'; readelf -Wd "$O" | grep -E 'NEEDED|RPATH|RUNPATH|FLAGS'; readelf -Wl "$O" | grep -E 'INTERP|GNU_RELRO|GNU_STACK'
! readelf -Wd "$O"|grep -E 'libchrome.so|libevent.so|RPATH|RUNPATH'
! nm "$O" | grep 'flame_venus9kVerifiedE'; nm "$O" | grep -E 'flameC2AcceptNativeProof|localProofGate|kKernelRelease|kVideoNode'; ! nm -D "$O" | grep -E 'registerAsService|addWithChain'
sha256sum "$O"; stat -c '%s bytes' "$O"
