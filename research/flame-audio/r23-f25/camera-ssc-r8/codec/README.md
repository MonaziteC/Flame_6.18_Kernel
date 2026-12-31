# Flame F25 R8: unavailable legacy video encoder advertisements

Purpose: correct the three QTI hardware AVC/HEVC advertisements on the R7
vendor image while there is no compatible video encoding driver in the
R7 mainline kernel. Do not claim that this change enables any hardware
encoding. It is not an APK modification or camera metadata workaround.

## Baseline evidence
* R7 kernel 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7 .config SHA256
  d15da3593497ce256701b2a757a79f997d28f329158ac25f5331c3c52e1d407c:
  CAMSS enabled; QCOM Venus and Iris disabled. Exact boot DTB SHA256
  7aa5cee0b12b462ae85f3a7405096b428fc087c96f7650fabfe949a99c93f05d
  has no video-codec node at 0xaa00000.
* Actual R7 vendor image contains 32-bit
  /vendor/bin/hw/vendor.qti.media.c2@1.0-service (SHA256
  5a1cd5a7c51c4e73cc9b418a1d64592d197ccb1ff0a3e841acc3ca93cd57e87d),
  which dynamically links /vendor/lib/libqcodec2.so (SHA256
  28a2127aa8cd15865ff675394bf805b6cc7710c09e959bb219b89f8323cf6d37).
  The library uses the legacy msm_vidc /dev/video32 and /dev/video33
  device names. Its component enrollment and capability query sequence
  allows a component trait to remain even when a capability query fails.
* AOSP's MediaCodecsXmlParser treats enabled=false as disabled; builder
  skips disabled entries with no enabled domain. VideoCapabilities
  computes the intersection of XML and recognized level limits;
  with an empty AVC profile list, the default maximum is 99 macroblocks.
  A missing profile list alone does not permit XML to expand the limit.
  Regular codec selection checks required features, not nonempty
  profileLevels. The smallest actual R7 camera output 320x240 needs
  300 macroblocks and exceeds that fallback. All larger R7 output sizes
  exceed it as well.
* AOSP upstream:
  https://android.googlesource.com/platform/frameworks/av/+/master/media/libstagefright/xmlparser/MediaCodecsXmlParser.cpp
  https://android.googlesource.com/platform/frameworks/av/+/master/media/codec2/sfplugin/Codec2InfoBuilder.cpp
  https://android.googlesource.com/platform/frameworks/base/+/48b83a0025d2/media/java/android/media/MediaCodecInfo.java

## Candidate
Edit exactly three existing entries:
  c2.qti.avc.encoder
  c2.qti.hevc.encoder
  c2.qti.hevc.encoder.cq

Add enabled="false". Leave decoder, VP8 and HEIC entries unchanged in
this minimal targeted candidate, as well as the audio, software codecs,
camera HAL, camera capability metadata and other vendor files. Do not
label a broken hardware encoder as software. No profile/level/size
capability has been fabricated. Keep original aliases and all limits
for later restoration when the correct driver is working.

Reproduce:
  python3 patch-codec.py <R7-media_codecs_c2.xml> <R7-media_codecs_performance.xml> <R7-media_codecs.xml> <new-media_codecs_c2.xml>

The script refuses inputs that do not exactly match the actual R7
vendor image contents. Reverse the three attributes and byte-match
the original file. Correct performance XML updates do not change
enablement, and the parent XML includes the C2 definitions.

R7 inode attributes: root:root 0644, security.selinux
u:object_r:vendor_configs_file:s0. Preserve the existing metadata and
extended attributes when integrating this candidate. Both original and
new files fit in six 4 KiB blocks; still use normal filesystem tools,
not manual raw block editing.

## Limits
The missing video kernel driver and erroneous hardware advertisement
are confirmed offline. The codec-list failure mechanism matches the
runtime camera symptom, but actual per-device MediaCodecList order,
profileLevels, preview and physical capture have not been measured.
A later successful boot must confirm the three disabled entries are
absent, software encoder availability has not regressed, and the
original camera app produces real preview and JPEG. Restore the exact
R7 XML when the correct hardware driver and real encoding are restored.
