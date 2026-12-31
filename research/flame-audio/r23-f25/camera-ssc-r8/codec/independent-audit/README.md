# R8 codec visibility candidate — not yet integrated

Current R7 runtime query is required before using this candidate. The codec-list
XML describes vendor components even when the physical codec backend is absent.
R7's verified boot DTB contains CAMSS, but no Venus/Iris/vidc node; the R7 kernel
does not enable the corresponding hardware decoder/encoder drivers. The original
vendor QTI C2 XML announces hardware AVC/HEVC ranges and the actual QTI C2
library references the old stock V4L device nodes. This is inconsistent with
working camera service capabilities, but does not establish what MediaCodecList
currently advertises: Android also requires a working Codec2 component interface.

The candidate adds exactly three `enabled="false"` attributes:
- c2.qti.avc.encoder
- c2.qti.hevc.encoder
- c2.qti.hevc.encoder.cq

No component is relabelled as software. No decoder, VP8, HEIC, audio entry, alias,
limits, ranking, performance XML, profile XML, service, manifest, hardware
driver, security policy, or graphically relevant file is changed. The enabled
state of other still-unverified video components is intentionally out of scope.

## Actual PixelOS source routing and semantics

PixelOS `seventeen` manifest removes AOSP frameworks/av and replaces it with
[PixelOS-AOSP/android_frameworks_av](https://github.com/PixelOS-AOSP/android_manifest/blob/seventeen/snippets/pixelos.xml).
The exact [Codec2InfoBuilder](https://github.com/PixelOS-AOSP/android_frameworks_av/blob/seventeen/media/codec2/sfplugin/Codec2InfoBuilder.cpp)
blob `038272185b8ebd4ecab024d22409717d56d7e22c` parses the software APEX XML,
vendor codec2-specific XML, and normal XML files. It checks component metadata and
requires canonical entries. The explicit codec-disable check occurs before
published codec-info creation. A disabled domain-free entry is skipped. A trait
alias missing a distinct XML entry can only attach to an *already published*
canonical entry, so an alias does not restore a disabled canonical entry.

The matching [MediaCodecsXmlParser](https://github.com/PixelOS-AOSP/android_frameworks_av/blob/seventeen/media/libstagefright/xmlparser/MediaCodecsXmlParser.cpp)
blob `ae7147c1612222d7c087374ab607d9b5eeab88d8` maps the explicit false attribute
to its disabled marker. A plain `update=true` for an existing codec does not
change enabled state unless accompanied by an explicit enable/minsdk attribute.
Keeping the canonical entries avoids dangling performance-update targets.

The verified original vendor normal XML includes just the C2 and Dolby audio
files. All three corresponding performance updates remain valid, with no
enable/minsdk/domain attributes. The two canonical OMX aliases remain in their
original entries; no distinct enabled alias definition exists in these actual
vendor files. Unseen product/system/APEX override content, and the actual phone's
MediaCodecList result, must still be checked as part of the proposed single
runtime probe. No new user-side probe is provided here because the coordinating
task already prepared a Java MediaCodec/Camera2 probe.

## Reproduce and verify

Run against copies of the exact user's R7 vendor/etc media XML files. The
generator verifies all five input hashes (including media profiles) before
writing one new file; refuses other variants, preserves the complete XML bytes
except the three insertions, and checks every codec subtree, include, alias and
performance update.

    python3 -B patch_codecs.py /absolute/path/to/R7/vendor/etc /absolute/path/to/media_codecs_c2.xml

Output SHA256: `98224ece20e42f975ef7de55a6fff849cf6c20af3b7808240a5669d72b5c26db`.
The same candidate was constructed independently by another reviewer and
verified byte-for-byte equal. Preserve the original file mode/owner/SELinux
label if eventually integrated. No original proprietary vendor XML or binaries
are part of this *source-only* handoff.

The camcorder profiles in stock R7 XML remain inconsistent with its single
18-fps camera (e.g. nonexistent camera IDs and 4K/60/240-fps profiles). A later
profile change must be tied to honest software encoder and camera compatibility;
do not empty all encoder profiles: PixelOS's
[MediaProfiles](https://github.com/PixelOS-AOSP/android_frameworks_av/blob/seventeen/media/libmedia/MediaProfiles.cpp)
build initialization requires at least one camera id contributed by an actual
EncoderProfile. Publishing no valid encoder profile without a framework change
may abort legacy profile initialization. No profile is guessed here.
