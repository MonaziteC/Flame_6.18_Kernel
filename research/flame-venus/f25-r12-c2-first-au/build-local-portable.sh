#!/bin/bash
# Source-only reproducible link recipe; no installs, no device commands.
# All real prior R11 objects/static archives/vendor link inputs and all R12
# objects are reviewed pinned. Never link after a hash mismatch.
set -euo pipefail
[[ $# -eq 3 || ($# -eq 4 && $4 == --compile) ]] || { echo 'usage: build-local-portable.sh PREVIOUS_R11_BUILD NEW_OBJECT_DIR NEW_OUTPUT_DIR [--compile]'; exit 2; }
: "${FLAME_C2_PLATFORM_ROOT:?exact pinned C2 platform and static archives}"
: "${FLAME_NDK_LLVM_ROOT:?exact NDK r28c LLVM root}"
: "${FLAME_SYSTEM_LIBLOG_INPUT:?exact pinned system liblog linker input}"
G=$(cd -- "$(dirname -- "$0")" && pwd); T=$(realpath "$1"); J=$(realpath -m "$2"); L=$(realpath -m "$3")
P=$(realpath "$FLAME_C2_PLATFORM_ROOT"); N=$(realpath "$FLAME_NDK_LLVM_ROOT"); LOG=$(realpath "$FLAME_SYSTEM_LIBLOG_INPUT")
[[ ! -e "$L" ]] || { echo 'Output directory must not exist'; exit 2; }
if [[ $# -eq 4 ]]; then
 [[ ! -e "$J" ]] || { echo 'Compile object directory must not exist'; exit 2; }; mkdir -p "$J"
 # Matching exact R12 compile-time kernel-release flag is in compile-portable.sh.
 # Path-dependent object bytes must be independently reviewed/re-pinned if
 # different. This script refuses mismatched new outputs rather than hiding them.
 for f in decoder/v4l2/V4L2Decoder.cpp decoder/v4l2/V4L2ComponentFactory.cpp decoder/components/DecodeComponent.cpp decoder/components/VideoFrame.cpp decoder/components/VideoFramePool.cpp gate/FlameC2LocalGate.cpp; do
  bash "$G/compile-portable.sh" "$G/$f" "$J/$(basename "$f" .cpp).o"
 done
 bash "$G/compile-portable.sh" "$G/harness/c2_local_proof.cpp" "$J/local-c2-proof.o"
 # Consumer TU recompiled with new header was byte-identical to old reviewed
 # actual object; recompile and confirm (or pre-provide exact object).
 bash "$G/compile-portable.sh" "$T/source/v4l2/V4L2DecodeComponent.cpp" "$J/V4L2DecodeComponent.o"
fi
[[ -d "$J" ]]; mkdir -p "$L"
python3 - "$G/TARGET-PINS.json" "$T" "$J" "$P" "$LOG" "$L/objects.list" <<'PY'
from pathlib import Path
import hashlib,json,sys
pin,t,j,p,lg,out=map(Path,sys.argv[1:]);d=json.loads(pin.read_text())
assert d['kernel_release']=='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus'
assert d['native_receipt_path']=='/data/local/tmp/flame-r12-native-c2.proof'
assert d['public_c2_registered'] is False and d['runtime_tested'] is False
def check(f,h):
 actual=hashlib.sha256(f.read_bytes()).hexdigest();assert actual==h,(str(f),actual,h)
for n,h in d['reused_real_objects'].items():check(t/'objects'/n,h)
for n,h in d['reused_local_objects'].items():check(t/'local-only/objects'/n,h)
for n,h in d['new_local_objects'].items():check(j/n,h)
for n,h in d['static_source_archives_sha256'].items():check(p/n,h)
for n,h in d['vendor_direct_link_inputs_sha256'].items():check(p/'r9-vendor-audit'/n,h)
check(lg,d['system_liblog_link_input_sha256'])
order='V4L2ComponentCommon V4L2ComponentStore V4L2DecodeComponent V4L2DevicePoller VideoDecoder VideoFramePool ComponentStore DecodeComponent V4L2ComponentFactory Common Fourcc H264 H264NalParser HEVCNalParser NalParser VideoPixelFormat VideoTypes VideoFrame V4L2Decoder V4L2Device DecodeInterface FlameC2LocalGate local-c2-proof'.split()
paths=[]
for n in order:
 n+='.o';roots=[(d['reused_real_objects'],t/'objects'),(d['reused_local_objects'],t/'local-only/objects'),(d['new_local_objects'],j)]
 matches=[root/n for db,root in roots if n in db];assert len(matches)==1,n;paths+=matches
assert len(paths)==23
out.write_text('\n'.join(map(str,paths))+'\n')
print('Verified 23 exact real objects and static/vendor link inputs.')
PY
mapfile -t obj < "$L/objects.list"
"$N/bin/aarch64-linux-android35-clang++" -nostdlib++ -pie \
 -Wl,-z,defs,--no-undefined,--as-needed,-z,relro,-z,now,-z,noexecstack,--allow-shlib-undefined,--gc-sections,--exclude-libs,ALL \
 -Wl,-Map,"$L/link.map" -o "$L/flame_c2_probe" "${obj[@]}" \
 -Wl,--start-group "$P/libflame-chrome-source.a" "$P/libflame-event-source.a" "$P/libflame-b64-source.a" -Wl,--end-group \
 "$P/r9-vendor-audit/"*.so "$LOG" -ldl -lm -lc
python3 - "$G/TARGET-PINS.json" "$L/flame_c2_probe" <<'PY'
from pathlib import Path
import hashlib,json,re,subprocess,sys
p,o=map(Path,sys.argv[1:]);d=json.loads(p.read_text());h=hashlib.sha256(o.read_bytes()).hexdigest();assert h==d['elf_sha256'] and o.stat().st_size==d['elf_bytes'],(h,o.stat().st_size)
dyn=subprocess.check_output(['readelf','-Wd',str(o)],text=True);needed=re.findall(r'\(NEEDED\).*\[(.*)\]',dyn);assert needed==d['direct_needed'];assert not re.search(r'RPATH|RUNPATH|TEXTREL|libcodec2_hidl@1.0.so|libchrome.so|libevent.so',dyn)
syms=subprocess.check_output(['nm','-D',str(o)],text=True);assert not re.search(r'InputBufferManager|registerAsService|addWithChain',syms)
assert 'flame_venus9kVerifiedE' not in subprocess.check_output(['nm',str(o)],text=True)
b=o.read_bytes();assert d['kernel_release'].encode()+b'\0' in b and d['native_receipt_path'].encode()+b'\0' in b
print(h,o.stat().st_size,'exact reviewed ELF (not a hardware test)')
PY
