# R11 local in-process C2 debug proof, no public registration

This separate executable exercises actual `V4L2ComponentStore`,
`DecodeComponent`, V4L2 MMAP decoder, and real C2 linear/graphic allocator
and mapping. It is **not** Android MediaCodec/public C2 HAL registration or
production readiness. It does not modify system, media codec XML, VINTF,
SELinux, permissions, GCam, RAW or codec ranking. Existing root debug-only
caller explicitly authorized by device owner; do not make any domain
permissive or change policy. The checked existing `u:r:su:s0` debug domain
may already be typepermissive in this userdebug build although global
Enforcing=1; this is not evidence for normal enforcing mediacodec domain.
Actual execute/linker/allocator/device denial or failure stops, no fallback.

## Scope and exact executable

`TARGET-PINS.json` records all actual input source-object pins and final
ELF hash. Current AArch64 PIE `/tmp/f25-r11-c2-preflight3/local-only/flame_c2_probe`:
982000 bytes, SHA256 `037085f4bd9ba9de8249b8c6e9093a8242c8015010a060e611ebe200146ffe33`.
Real 23 object link includes local-only runtime gate and final A1 harness,
three local gate-sensitive rebuilt TUs, 18 previously rebuilt genuine
adapter TUs, actual e121 libchrome/589c libevent/5dac modp_b64 source-built
static archives. Direct link uses exact audited R9/R10 vendor dependencies
and liblog, -z defs / no undefined direct code, RELRO/NOW/NX, `/system/bin/linker64`,
no RPATH/RUNPATH, no libchrome/event DT_NEEDED, no production `kVerified`
symbol, no registerAsService/addWithChain/Codec2Client dynamic registration.
Actual vendor linker/mapper/device runtime still requires proof. A2 verified
42 actual vendor transitive DSOs in existing R10 image unchanged vs audited
inputs; remaining normal system/LLNDK dependencies are not substituted.
No target executable bytes or proprietary DSO belongs in this source manifest.

The separate dormant production service actual source build links as before
with immutable `kVerified=false`, SHA642ada2500755c80f309515758ee214e45389a29d65ca486e5d93630a8aa9ab7,
not installed. See prior `f25-r11-c2-preflight3` exact source manifest and
same-boot VINTF/cache blocker. No production service in R11.

## Host and local evidence chain

Run only AFTER native exact real 24-frame H264/PTS/EOS PASS, actual HFI
FLUSH/STOP/RELEASE/UNSET/END status0 verified by the host from current boot
live kernel log, core HFI_READY and no fatal alerts, same boot/process
identities, full teardown and no concurrent clients. Never run if native
failed or actual original sensor session is unstable. Host copies exact
native stdout transcript (not raw full log) into root-owned regular
single-link `/data/local/tmp/flame-r11-native-c2.proof` mode0600 <=512KiB;
AFTER independently reviewing real END, appends exactly one final line:

```
FLAME_C2_NATIVE_END_VERIFIED boot_id=<uuid> kernel=<literal release> node=/dev/videoN profile=456 outcome=END status=0
```

This is a host receipt, not kernel cryptographic proof. Root has write
access; receipt parser does not claim authentication of a deliberately
forged privileged file. Local `nativeReceipt` requires exact native note
lines for physical gate/fixture/marker, 24 ordered actual frame values
matching independent expected quadrants and exact PTS, no fail, one
cleanup/core-ready/PASS summary, and the final exact same-boot host END
receipt. It cannot create proof itself. Gate rechecks live root
CAP_SYS_ADMIN, SELinux `u:r:su:s0` and Enforcing=1, actual exact kernel
release `6.18.39-4k-g3dd93d5f1d92-dirty-f25-r11-ssc-venus`, actual DT model
Google Pixel 4, current boot_id, core sysfs HFI_READY profile456, reviewed
gate/decode/queue module params, **flame_android_c2=N**, no encoder, exact
video device name and physical parent and major81, native one-shot marker
root0600 matching boot_id. Local gate has a separate root0600 flock+boot_id
one-shot `/data/local/tmp/flame-venus-c2-local.once` committed BEFORE any
C2 device open, no second attempt/retry. No default kVerified=true: local
header explicitly uses runtime `localProofGate()` and only validated local
process arms an internal atomic false→true; post release clears it.

Public Android17 standard linkerconfig baseconfig maps `/vendor/bin/` to
vendor namespace and `/data/local/tests/vendor` explicitly to vendor-test
namespace (not an override). R11 selected a single ordinary new diagnostic
file `/vendor/bin/flame_c2_probe` generic vendor_file root:shell mode0755
(no init/manifest/service or policy expansion); exact inode/hash/metadata
reviewed independently. Alternative documented test path only for future
explicit plan if actual live linkerconfig mapping verified, never switch
paths after a failed attempt, no LD_LIBRARY_PATH/direct linker overrides.

Host invocation after all gates, exact same fixture:

```
/vendor/bin/flame_c2_probe --reviewed-local /path/to/exact/fixture.h264 <boot-id> 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r11-ssc-venus /dev/videoN 456 /data/local/tmp/flame-r11-native-c2.proof
```

Harness source `f25-r11-c2-local-proof1/c2_local_proof.cpp` SHA cdc08b9f…
uses genuine local ComponentStore, exact component name constrained baseline
AVC Level3 320x192 observed fixture, BASIC_LINEAR input and real graphic
allocator output. Separate 34-byte real CSD +24 exact original picture AUs
+empty EOS. Validates all 26 returned work ordinals, true mapped Y/U/V
fixture reference (no synthetic frame), 24 exact input/output PTS, EOS,
first actual stop and actual release, no late callback; no auto restart or
concurrent app. 65s hard deadline only kills own test process, driver owns
quarantine; never repeat. Only `LOCAL_C2_OUTPUT_OK code=0 ... host_end_required=1`
plus **fresh second actual HFI END after local anchor** and all host
postconditions is local proof success. Even that is local debug C2 data path,
not global framework MediaCodec/encoder/HEVC/GCam acceptance.

## Offline validations

24 pure synthetic native receipt parser positives/negatives under ASan/UBSan,
actual syntax and AArch64 target gate/3 modified TUs compile; A1 actual
harness target object and source fixture helper positive/negative sanitizer
checks pass. Complete real link no mock boundary. A1/A2/A5/A6 independent
source/ABI/debug domain review. No actual local C2 process run yet.

Source-only reproduction: `build-local.sh PREVIOUS_C2_PROOF_BUILD_DIR
EXACT_KERNEL_RELEASE_FILE NEW_OUTPUT_DIR` uses existing pinned sparse SDK/API37
headers, prior true 23-object dormant service build and A1 final actual
harness object, validates source/object/archive/DSO inputs against TARGET-PINS.
No downloaded binary, device operation or installation. A1 compile script
and previous public C2 build/link scripts are separate source artifacts.
Host pure receipt test:

```
c++ -std=c++20 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -no-pie test_receipt.cpp -o /tmp/flame-c2-receipt-test
ASAN_OPTIONS=detect_leaks=0 /tmp/flame-c2-receipt-test
sha256sum -c SOURCE-SHA256SUMS
```

Only files in SOURCE-SHA256SUMS are public-source handoff. No user logs,
compiled ELFs, proprietary DSOs, APKs, private keys or generated fixture
bitstream in public checkpoint.
