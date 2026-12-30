# SDSP-only transport node metadata — opt-in vendor source candidate

Not integrated. Not an image. Not a verified sensor fix.

The F18 normal-boot capture reports SLPI/modem/CDSP/ADSP running but no
reported SSC samples, and the real native `/dev/fastrpc-sdsp` node is
`0600 root:root`. This is inconsistent with the authorized stock vendor
service identities. The F15 vendor baseline (F6 ancestor SHA-256
`ab5a7da5bccbd081ed6b4e4e60fe4754f576b31999018cfa3a15779f839c67e1`,
F7/F15 do not edit these relevant files) has only legacy DSP paths in its
ueventd rules. Its qdsp SELinux file contexts do not label native SDSP.

The actual vendor service definitions give the `sensors` daemon UID
system and system/wakelock groups, and the `chre` daemon UID context_hub
and context_hub/wakelock groups. The sensor Multi-HAL has UID system and
a separate SELinux domain; it does not directly consume this replacement
native SDK. Do not grant it access until a verified consumer requires it.

Only on a source-built vendor candidate using the newly built private
SDSP consumers does this fragment make sense. Use the exact node and
current library's open mode: Qualcomm v1.0.10 (84e3eff) opens with
`O_NONBLOCK` (implicit O_RDONLY) and opens the normal system DMA heap
with O_RDONLY. The dedicated label + mode 0440/system:context_hub is enough
for these users; no aliases, new groups, 0666, O_RDWR, other DSPs,
new privileged domains, or runtime chown/chmod overrides.

Only the two already established service domains are permitted to open a
native SDSP node. SELinux ioctl xperms are restricted to normal INVOKE
(0x5203), sensor PD attach (0x5208), MEM_MAP (0x520a), MEM_UNMAP (0x520b)
and GET_DSP_INFO (0x520d). No root-PD attach, dynamic PD creation, static
creation, direct DMA allocation fallback, or legacy MMAP/MUNMAP is added.
The SDK's real reverse listener can request legacy remote heap MMAP64
in response to certain DSP callbacks; the candidate deliberately does
not permit that operation (it can affect secure memory assignment).
Whether that request is needed by Flame sensor firmware is unverified.
Do not treat an ignored/denied mapping as a successful remote operation.

The original service policy permits read/ioctl of the old ION allocator.
Only the standard non-secure system DMA heap replacement is added, and
only normal allocation xperm 0x4800, read/open/getattr. This existing
DMA-heap label covers system and system-uncached; no secure heap or
permission to the protected partitions. The native private SDK must
not fall back on an access error.

Source integration points (exact vendor build):
* append ueventd.fragment.rc to the existing vendor ueventd.rc;
* append file_contexts.fragment to the existing vendor file contexts;
* add sdsp_device.cil (versioned types for the pinned F15 platform) to
  the candidate vendor policy in its normal build.
* retain `audit.cil` as negative assertions in the offline strict
  check. Existing service IDs, vendor.sensors HAL, CHRE Android domain,
  system files and SELinux mode remain unchanged.

Never alter a live device or flash as part of this check. Run
verify-uapi.sh against the exact ACK 3dd93d5 source and the pinned
Qualcomm userspace with NDK r28c. Run strict-policy-check.sh with the
actual complete policy source, matching policy compiler and original
vendor CIL. A passed isolated header or regression check is not enough:
the whole real policy must pass neverallow and negative assertions.
If the baseline or candidate fails (even existing unrelated violations),
do not integrate or distribute a vendor image. Never disable neverallow
checks. Verify actual label/DAC, process identities, ordinary sensor
RPC/CHRE time-sync, and real HAL enumeration/events on a normal boot.
No duplicate daemon, policy weakening, Spark/Arch Linux service, or
fake framework state is part of this candidate.
