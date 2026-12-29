# Flame V29r8 R23-F10 playback DMA experiment

Base F9 4f3a80f on ACK 3dd93d5f1d92 with R23-F6 vendor. Apply f9-to-f10.patch at the patched ACK root after F9. No vendor, system, bootloader, DTB, initramfs, DSP binary, amp gain or protection changes. This is a research overlay for a requested RAM experiment. No release or CI requested.

## F9 phone evidence

The kernel ring snapshot covered only the last 25 seconds. The retained kernel records in logcat showed ADM OOB MAP, PP (4164 bytes) and UNMAP success, paired unmute readback, then ASM RUN success on FE 4 session 5. One millisecond later the SMMU reported a translation fault on SID 0x1b21, context bank 9, IOVA 0xffd80000. No first-period WRITE_DONE was recorded. Paired close readback followed 145 ms after RUN, then hw_free timed out. The timing strongly implicates the first PCM transfer. F9 did not log a buffer address to prove that association independently.

## Change

The ASM component has SID 0x1801. Its low nibble gives the same tag as 0x1b21 but does not make their IOMMU mappings interchangeable. Use the card's existing bound audio-calibration supplier for independent fixed playback allocations. Keep ALSA ownership, coherent free, capture path, existing ASM memory handle protocol, close and quarantine. Under the owner lock before ASM MAP revalidate the current supplier against the active CORE/AFE ticket. Check allocator identity, type, tag, alignment, complete allocation extent, supplier bus limit and tagged DSP address. Reject mismatches. No extra direct physical mappings, no SMMU bypass.

## Validation

Run python3 test-f10.py /path/to/patched/common. Mock devices exercise the extracted allocation and domain checks, including the rejected F9 address. Existing F8 ADM and F9 APR tests also passed. The optional Windows log filter selects the original fault, RUN, unmute and cleanup events on replay. Windows execution and actual hardware remain unverified.

On hardware look for Flame F10 PCM domain verified, ASM RUN, first-period WRITE_DONE, no new context faults, actual ringtone playback, clean close and repeat playback. Verify normal desktop, graphics and security services separately before considering release. No device logs or personal data included.

The rebuilt RAM image passed boot ID and payload verification, 420 module CRC checks and QEMU fixture firmware fstab, DM names, cgroup migration and PID1 handoff with the fixture explicit linker fallback. The fixture reboots at handoff and does not emulate the DSP or phone desktop.
