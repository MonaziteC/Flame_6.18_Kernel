# Pixel 4 flame R23-F9 experimental audio kernel

Apply f8-to-f9.patch with git apply from the ACK kernel root after the complete R23-F8 stack (3e67478, F8 patch SHA256 486c7a8dc1317e1eb035080a62c5386ee014e36498dcbaa973264420f3d3fb48). Verified 108 input hashes. This research overlay requires the R23-F6 development vendor on slot b. Keep the matching normal RAM loader, DTB, initramfs and command line. No system image changes. No CI or release requested.

F8 addresses the F6 4200-byte intent timeout by moving the 4164-byte ADM calibration into a shared buffer. F9 covers two possible failures that have not yet been observed on F8 hardware.

* The Flame GLINK nonblocking send path returns -EBUSY before TX when no remote intent is free. In sleepable strict ADM MAP, OOB SET, UNMAP and normal ASM memory setup/teardown only, allow eight more attempts separated by usleep_range(500, 1000). Stop on disconnect. Never retry short sends, other errors, DSP responses or response timeouts. No changes to RUN, WRITE, gain, protection, quarantine or teardown policy.
* Accept a dedicated ASM 0x10d93 MAP response with v1 EVENT 0x0081 as well as CMD_RSP 0x0181. Require the existing exact 36-byte envelope, 4-byte nonzero handle, session token, peer and port checks. A basic success cannot satisfy MAP. This is a compatibility hypothesis based on the ADM envelope.

Run python3 test-f9.py /path/to/patched/common with a host C compiler and UBSan. The test extracts the real helper, shape function and memory callback with mock transport and locking. 72 send and 17 reply cases passed, as did the existing 43 F8 ADM tests. Patch replay reproduced all three inputs to the build.

Built incrementally on ACK 3dd93d5f1d92 with Debian clang 19.1.7. The local config adds only a disabled DRM_MSM_VALIDATE_XML entry compared with the F4 build config. No phone validation yet. Desktop, security services, graphics, actual DSP mapping, PCM progress, physical playback and clean repeated playback require device evidence.

Packed-image checks passed. The loader, DTB and ramdisk hashes match F8. All 420 CRCs for eight modules match vmlinux.symvers. QEMU virt with the extracted kernel and ramdisk reached PID1_READY, mounted all four fixture partitions, then reported CI FIRMWARE FSTAB OK, CI DM NAMES OK, CI CGROUP MIGRATION OK and CI PID1 HANDOFF OK. This fixture deliberately reboots at handoff and cannot exercise the phone DSP.
