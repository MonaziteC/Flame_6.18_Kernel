# Flame checked ISP paired development-signing/link checkpoint

**Source and hash receipts only. No binaries, signing private key, images,
sensor calibration, physical logs, or automatic release.** The current R15
processed camera remains the production/rollback baseline. The new pair is
an offline development candidate for the opt-in checked RAW research
introduced by sibling checked-isp-receipt/0002-flame-checked-ipa-isp-frame-receipts.patch.
No public RAW/HDR, GCam, SOE or optical sensor claim follows this build.

## Prerequisites

Use the exact pinned libcamera v0.5.2 source/build chain and R13 physical AGC
canonical link closure described by sibling README and existing
f25-r12-physical-agc / f25-r15-neon-nv12 source records. The original Android
API35 NDK r28c compile database, build.ninja, configuration header, generated
core Mojom and libcamera Mojo generator template zip are required. Retain
the audited R13 canonical delayed_controls, v4l2_device, SimplePipeline and
libyaml objects, existing libcamera-base and libcrypto dependencies and
the exact R15 NEON BGR-to-NV12 object. Verify pinned R15 production ELF
before linking any new artifact. Use Meson's normal Python tooling and
the pinned generator Jinja/Ply dependencies.

Apply the checked-ISP source patch to the exact base (the SimplePipeline
preimage is already the canonical R13 physical-control source), verify
the sibling base/candidate hash manifests. Prefer a full isolated candidate
checkout. For a partial overlay also copy the unchanged simple/module.h,
simple/ipa_context.cpp and libipa/fc_queue.cpp into the corresponding
candidate src/ipa directories; this ensures quote-includes resolve the
new context/FCQueue headers. No original build directory is modified.

## Reproduce the development pair

Use distinct directories and a private development-key path outside any
source/artifact/public directory. The linker refuses using the stock
verification public-key identity and never reads the old private key.
A newly issued RSA key necessarily creates a different signature and core
public DER; repeating with the same privately retained development key,
exact source and toolchain reproduces this candidate's binary identities.

Example shell (set variables to your authorized local paths):

    python generate-interfaces.py --base-source "$BASE" --candidate-source "$CANDIDATE" \
      --android-build "$ANDROID_BUILD" --python-deps "$HOST_PYTHON_DEPS" \
      --out "$GEN"
    python compile-objects.py --base-source "$BASE" --candidate-source "$CANDIDATE" \
      --canonical-physical "$CANONICAL/work" --android-build "$ANDROID_BUILD" \
      --generated-build "$GEN" --out "$OBJECTS"
    umask 077
    mkdir -p "$PRIVATE_DEV_KEY_DIR"
    chmod 700 "$PRIVATE_DEV_KEY_DIR"
    PYTHONPATH="$HOST_PYTHON_DEPS" python link-signed-pair.py \
      --source "$BASE" --android-build "$ANDROID_BUILD" --canonical "$CANONICAL" \
      --retained "$RETAINED_LIBS" --objects "$OBJECTS" --neon-object "$R15_NEON_OBJECT" \
      --r15-elf "$R15_ELF" --ndk-bin "$NDK_BIN" \
      --key "$PRIVATE_DEV_KEY_DIR/flame-checked-ipa-dev.pem" --out "$SIGNED"
    python audit-signed-pair.py "$SIGNED" "$R15_ELF" "$RETAINED_LIBS" \
      "$CANONICAL/original-public.der"
    python test-default-lut.py "$BASE" "$CANDIDATE" "$GEN" "$ANDROID_BUILD" "$FIXTURE_OUT"

The signing script uses the actual upstream gen-ipa-priv-key.sh RSA2048,
gen-ipa-pub-key.py and ipa-sign.sh SHA256 workflow. It embeds the matching
new public DER into both compiled cores, signs the actual stripped new
IPA binary, verifies the signature, and checks that both the old public
key and old signed IPA are incompatible. The old stock private key is
never read. Do not use an old signature to authorize changed bytes.
The original R15 bytes are recreated and compared before any candidate link.

There are two paired development cores with the same SONAME and key:
libcamera-default.so (strict opt-in compile define absent) and
libcamera.so (strict RAW research define present, but hidden RAW still
not advertised). Both link with the same v1 IPA and worker. They are NOT
interchangeable with the previous v0 IPA. Do not install either pair unless
an actual independent deployment review covers vendor path placement,
proxy/IPA signature policy, SELinux and exact runtime health.

## Actual offline results

All actual paired TUs and all 16 libipa TUs compiled against the pinned
NDK API35 commands with -Werror, including all 11 directly affected/core/
generated units and an independent default-off SoftwareIsp compile.
The link uses --no-undefined for the IPA rather than the permissive
upstream link. Both cores, IPA and proxy worker are real AArch64 ELF with
RELRO/NOW; the exact R15 NEON object is retained. File-prefix remaps make
new build-name strings independent of private workspace paths. The actual
generated interfaces were independently regenerated and all hashes matched.

Existing camera.msmnile.so imports 94 required symbols from R15 libcamera;
both new cores retain each symbol, required type/binding/visibility and
object-size ABI, exact SONAME and ordered NEEDED dependencies. The linked
new IPA needs 36 core symbols and worker 35; both complete link closures
succeeded. Actual IPA module API remains 1; pipeline version is now 1
(v0 old IPA deliberately rejected by core selection and key). Signature
verification and old-key/old-IPA negative cases passed. Current metadata
and source receipts report no phone qualification.

Default processing equivalence tests extract the actual old/new LUT
methods, keep real libcamera RGB/Matrix/DebayerParams types and use the
minimal actual context declarations needed by the algorithms. ASan/UBSan:
20,000 full RGB/CCM table states byte-identical with checked mode off;
checked stale-CCM gains force fresh tables and exact gain receipt; invalid
gains rejected. R15's separately validated pixel-exact NEON object is
unchanged. This is numerical/link evidence; no actual Camera2 session or
phone performance has been run. Existing ordinary processed path is the
first physical paired candidate acceptance test; hidden RAW follows only
with measured physical sequence, authentic calibration and paired worker
proof. See sibling roadmap.
