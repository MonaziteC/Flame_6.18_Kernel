# Flame SM8150 video codec — isolation and readiness audit

Status: **blocked, not hardware-validated**. This note is not a driver port or an
instruction to enable the video codec. It is an independent review based on
Flame `d3a2606143a78fd0adade39747da7fc7f22304b2` (v29r5) and ACK
`3dd93d5f1d922d5aa97103f2322c46b724c62e17`, compared with the known
unstable Flame `8334fff27d9de9f3a3be35a606ca72c533ffdf7b`. Leave the
stable DT video-codec node disabled. Do not combine this work with the stable
RAM kit, change security boundaries or advertise working hardware decode.

## Findings

- The stable baseline has VIDEO_QCOM_VENUS built in, but its board video-codec
  node has explicit disabled status. This is a valid inactive configuration,
  not evidence of a functioning codec.
- The stable 0010 patch is a resource descriptor in `venus/core.c`; it
  selects HFI 4XX. The pinned ACK driver enumerates HFI 1XX/3XX/4XX/6XX;
  it has no native HFI 5XX path. In the unstable tree, 0010 expands into 18
  modified source files including firmware, HFI queue/protocol, power
  management and V4L2 session handling. The 5XX support is cross-cutting; a
  resource-only patch or cherry-picking just a few protocol hunks cannot
  establish functioning decode.
- The unstable tree enables the board codec and changes the global SMMU path
  at the same time. Its imported downstream implementation includes custom
  firmware, memory and debug paths inconsistent with the standard isolation
  boundary. Removal of one problematic call is insufficient: the protocol,
  lifecycle and resource paths are interdependent. No part of that security-
  sensitive alternate implementation is recommended for reuse. Runtime
  failure evidence is user-supplied; source inspection identifies independent
  risks but cannot prove which one caused the hard lockup.
- The pinned ACK has an Iris driver, but its match table and platform data do
  not cover SM8150 Iris 1. A newer upstream proposal is promising but is not
  yet a mature replacement to backport. It is a 3-patch binding/driver/DT
  series dated 2026-12-07. The author said on 2026-12-14 it had not run on
  hardware and an interrupt-clear bug had been found. On 2026-12-16 a
  maintainer identified an unmerged IOMMU infrastructure dependency and
  explicitly deferred the DT change until those dependencies land. Do not
  treat SC8180X DT data as a validated Pixel 4 v2.0 configuration.

## Review references

- Linux kernel mailing list, upstream proposal and actual author/reviewer
  follow-ups, 7–17 Dec 2026:
  https://lore.landau.one/lkml/4oikpiwwg6mmma7egfbhjq42zwjblywhlxea2qlzpqxolf4gxc@lfevq77pxgsy/T/
- Proposed series overview:
  https://lists.openwall.net/linux-kernel/2026/12/07/2962
- Local evidence: pinned ACK `drivers/media/platform/qcom/venus/{core.c,hfi_helper.h,hfi_platform.c,firmware.c}`,
  `drivers/media/platform/qcom/iris/{iris_probe.c,iris_firmware.c,iris_platform_common.h}`;
  both Flame revisions' `patches/drivers/0010-media-venus-add-sm8150-support.patch`,
  `configs/flame.config`, and `dts/sm8150-google-flame.dts`.
  The project handoff identifies firear/beyond2q-linux 6.18.60 as a comparison
  source; the previously imported patch was audited in the local Flame tree,
  not newly verified on its reference hardware.

## Candidate acceptance conditions

1. Use an SM8150-specific, complete protocol/driver implementation backed by
   credible hardware evidence and reviewed dependencies. No guessed
   cross-SoC resource values and no partial compatibility descriptor.
2. Retain standard kernel IOMMU isolation, signed firmware authentication,
   protected memory policy, SELinux Enforcing and the platform security
   components. Retain ordinary power/clock/reset and V4L2 lifecycles; reject
   experimental memory/debug routes, global isolation changes or unsigned
   fallback. Any requirement for those changes is a blocker, not a reason
   to relax them.
3. Keep the device disabled in the stable configuration. Review a separate
   candidate with exact source provenance against the pinned ACK and use
   the ordinary build path with warnings treated as errors. Confirm compiled
   DTB and config match the reviewed configuration and that the normal
   packaging and validation scripts pass. Do not claim an apply check is
   a compile or a runtime audit.
4. After a compatible candidate exists, obtain separate authorised device
   validation: stable desktop, ADB and all previously working remoteproc and
   peripheral functions; Android reports the actual hardware codec rather
   than software fallback; repeated open/play/stop H.264 sessions remain
   stable; no kernel fault, reboot, hung media service or regression. Any
   lockup or protection failure disqualifies it. Real-device evidence is
   required before marking the red item green.

## This review's verification limits

The two revisions and ACK reference were read and compared; no kernel code,
DTS, config, driver match table, boot script, shared workspace or security
path was modified. No candidate kernel build, hardware probe or phone test
was run. For now there is no defensible functional Venus/Iris patch to
merge. The review document can be applied independently.

## Public vendor compatibility evidence (metadata only)

These sources establish historical/reference expectations, not the contents
of the user's custom vendor image (which was neither acquired nor opened).

- The public Android 11 flame-specific vendor extraction manifest lists
  `vendor/firmware/venus.mdt` and the five split files
  `vendor/firmware/venus.b00` through `venus.b04`. It also lists the
  vendor Codec2 service manifest `vendor/etc/init/vendor.qti.media.c2@1.0-service.rc`
  and `vendor/etc/media_codecs_c2.xml`. This supports the expected historical
  filenames and media-layer presence, but the list does not provide per-file
  size, hash, firmware revision or proof of what's installed now.
  Reference: https://github.com/AOSiP-Devices/device_google_coral/blob/eleven/flame-proprietary-files-vendor.txt
- Google's AOSP coral device tree contains reference configurations for both
  OMX and Codec2. The public Android 13 benchmark XML distinguishes the QTI
  H.264 decoder (`c2.qti.avc.decoder`) from the software Android decoder;
  its recorded 1080p figures are 369 fps and 23–24 fps respectively. It also
  records the QTI HEVC decoder. These historical numbers show why enumeration
  and successful playback alone do not establish hardware use; they are not
  an acceptance target for the current system. A later reference OMX XML
  also lists Qualcomm AVC, HEVC and VP9 decoding and distinct protected-content
  entries. Do not claim the latter are supported by a new implementation or
  weaken the protection to make their registration succeed.
  References:
  https://android.googlesource.com/device/google/coral/+/refs/tags/android-13.0.0_r31/media_codecs_performance.xml
  https://android.googlesource.com/device/google/coral/+/refs/tags/android-platform-15.0.0_r22/media_codecs_omx.xml
- The public LineageOS coral build also copies its open media XML files into
  the vendor media configuration paths. The current LineageOS 24.0 tree is a
  reference only, and does not establish the proprietary file set or exact
  HAL of the custom PixelOS vendor.
  Reference: https://github.com/LineageOS/android_device_google_coral/blob/lineage-24.0/device-common.mk
- Public linux-firmware WHENCE records generic Venus 5.2 firmware release
  `VIDEO.VE.5.2-00023-PROD-2`, with its MDT name linking to an MBN file.
  The same catalog separately records VPU 1.0 release
  `VIDEO.VPU.1.0-00119-PROD-1`. Those labels are firmware-catalog metadata,
  not proof of Flame signature compatibility, equivalence or admissibility.
  Do not substitute either for the established device-selected firmware.
  Reference: https://kernel.googlesource.com/pub/scm/linux/kernel/git/firmware/linux-firmware.git/+/e2c1b151087b2983249e106868877bd19761b976/WHENCE
- Google's published Pixel driver archive hashes refer to whole vendor-image
  distributions, not individual Venus files, and cannot authenticate a
  modified vendor image. No per-file sizes/hashes were independently verified
  for the user's image. Reference: https://developers.google.com/android/drivers/

**Effect on readiness:** historical file presence makes firmware naming a
plausible non-blocker, but the exact signed version and Android vendor media
ABI remain unverified. A functioning Linux V4L2 decode path would still need
separate Android HAL compatibility evidence. The audit's blocked disposition
is unchanged; no replacement firmware, security configuration or vendor
modification is proposed. No firmware binaries or images were downloaded.

## Isolation review: Codex v29r8 (12b38d6)

Revision `12b38d695db1875e900cbf7329b2666d0e9b3db8` was reviewed
read-only against the pinned ACK and prior unstable revision. The static
video/SMMU isolation checks pass:

- The actual Git tree no longer includes 0010 or 0016; remaining nested
  patches do not modify the Venus/Iris driver, video clock provider or
  the IOMMU driver. `CONFIG_ARM_SMMU=y` and `CONFIG_ARM_SMMU_QCOM=y`
  remain requested.
- The board DT removes the experimental active video-codec node and global
  SMMU special-case altogether. The ACK's SM8150 SoC DT has no corresponding
  enabled Venus/Iris node, and the project's remaining DTS/patch set has
  no SM8150 codec enablement. A retained no-map firmware memory reservation and
  the standard video clock provider are not equivalent to enabling video decoding.
- `configs/flame.config` explicitly disables VIDEO_QCOM_VENUS; the updated
  build script also fails if the final generated config enables the driver
  as built-in or module. `bash -n` passes for the committed script.
- Minor unrelated packaging observation: `scripts/build.sh` Git mode
  changed from executable to non-executable. The current documented/CI entry
  points invoke it via Bash, so they remain compatible; a direct invocation
  would fail and the executable mode should be preserved.

These are source-level observations only. No final generated config, DTB,
kernel image or real phone was tested by this audit. The root build must
confirm the disabled config, absence of an active video-codec node and no
unexpected SMMU changes on compiled artifacts, followed by normal regression
testing. Do not turn the red codec item green on the basis of this static
pass; the revision deliberately isolates it from the baseline.
