# Flame V29 diagnostic RAM boot

Unlocked Pixel 4 flame, active slot b only. Keep all files together beside Windows platform-tools. Run powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Probe.ps1 -Boot
USB reserved for CDC during diagnostic boot. No ADB. Collect boot-v29-*.log, and usb.log if no frames. The host stops after 180s, phone does not automatically stop. This boots the installed OS which can write data. No flashing or formatting.

Fields are boot UUID, uptime, process IDs by exact comm (zero means no matching sample), then cumulative kernel message substring counts m0..15 in stream.h declaration order. Counts are mentions, not failure codes. Short processes can be missed. No raw messages transmitted. USB ownership differs from normal boot and Android can still disconnect the gadget. Does not verify HAL operations or desktop.

c/n/e 0..5 = bounded message count, first failing request number and errno for QSEECom open/ioctl, Citadel open/ioctl, DRM open/ioctl respectively. No payloads. x0..4 = HWC, SurfaceFlinger, QSEECom daemon, TEE Keymaster, Citadel Keymaster last observed signal +128 or exit +256. Zero means no matching record. Early failures can be benign probes. 

V21 enables the stock SCSI generic driver for the vendor UFS RPMB client. No SG commands are issued by the collector. Android vendor services may communicate with persistent hardware. Only use on a test phone. The legacy ION shim accepts ordinary system heap 25 via permission-checked native dma heaps. No protected heaps, GPU userspace replacement or display HAL replacement.
Slots 6,7,8 show system heap allocation, SG open and ioctl. Stage 0=no report, 1=board, 2=control, 3=device init, 4=DT, 5=CE, 6=clock, 7=bus, 8=app region, 9=threads, 10=device creation, 11=ION registration, 12=pool error. pe=errno of latest probe step.

V29 keeps the stock listener readiness wait and the separate StrongBox wait; it does not report either as satisfied unless the system reaches it normally. With a failing vendor daemon it can stop earlier than V21. The temporary test uses RAM for /data and /metadata; it does not validate unlocking or booting with your real userdata.

V29 enables ordinary extended attributes on the diagnostic RAM filesystem without changing Android policy. CI checks write, read, and removal on both temporary mounts. This does not demonstrate that the vendor daemon starts, or that a real phone reaches the desktop.

Anonymous diagnostic fields:
- n8: first failed SG request when recognized (0x2285 SG_IO, 0x2288 SG_GET_KEEP_ORPHAN, 0x5388 vendor UFS query). Zero is unrecognized or no recorded failure; use e8 to distinguish. Older V21 values were only the command number's low byte.
- st0–2/sn0–2/se0–2: init start attempts, name lookup misses and termination records for QSEECom, TEE Keymaster and Citadel Keymaster, in that order. kd/kb count references to default/StrongBox Keymaster, not successful registration.
- gfx_ok/gfx_fail: simpledrm operation bitmasks; ge0–7 are the first errno per operation. Bit order: resources, connector, DMA-BUF import, framebuffer, atomic TEST_ONLY, real atomic commit, legacy modeset, page flip. A success is not proof of a displayed frame.
- bph: accumulated init milestones. Bit values 1=late-fs, 2=StrongBox wait started, 4=wait exited successfully, 8=wait exited with error or signal, 16=post-fs-data, 32=zygote-start, 64=primary zygote started, 128=secondary zygote started. An absent bit is not proof that a milestone was never reached.

V29 supports only privileged UFS 0x5388 READ_DESC requests for device, geometry and unit descriptors on floral. No new write commands or provisioning. uok/ufail record success/error bitmaps, bits 0..3 = header/permission, device, geometry, unit. ue0..3 retain first errno per class. No descriptor bytes sent via CDC.

V29 pins and wakes the UFS device WLUN for descriptor reads. pmerr tracks wake errors. opok/operr are accumulated qseecomd open successes/failures, oe0..11 first errno: bootdevice SSD, legacy SSD, by-partlabel SSD, QSEECom, ION, wake_lock, RPMB config, bootdevice, RPMB/SSD/DRMFS/DRMTime libraries. An absent marker is inconclusive. Display allocator and composer are also started before the listener wait. No change to listener or StrongBox checks. No persistent partition unlocked.


V29 tries to keep UFS awake until reboot. pwr bits 0/1/2 mean the controller power/control, device WLUN power/control and clock gating writes succeeded. This can increase power draw. Missing nodes are nonfatal. Before starting vendor.qseecomd, init waits up to two seconds each for the SSD link. No partition contents are read by these checks.

opok/operr and oe12..16 also track card0, renderD128, kgsl-3d0, system and system-uncached DMA heap opens by any process during the first 180 seconds. They do not identify a HAL. fx is the first observed daemon termination, with fok/ferr (open masks), fu/ff (UFS masks) and fc (QSEECom open records) frozen at that point in kernel log order. These are cumulative observations, not attribution to a process. Zero fx means no snapshot.

V29 preserves the original devtmpfs character device numbers for qseecom and ion in Android's fresh /dev (initially root-only, then normal ueventd handling). srcnodes/dstnodes bits 0 and 1 show discovery and node creation. Only the exact root-only group directive in the vendor.qseecomd service gains the Android wakelock group. No SELinux or block access rules change.
ssdo/wakeo are observed access mode masks for the bootdevice SSD and wake_lock opens: 1 read, 2 write, 4 read/write. avc bits 0..4 denote captured denial lines mentioning qseecomd, and subsets mentioning wake_lock, ssd, ion_device and qseecom_device. Missing audit records are inconclusive.
drmok/drmerr contain three 8-bit groups (simpledrm, msm, other) for DRM ioctl success and failure. Within each group bits 0..7 mean version, get capability, set client capability, set master, resources, connector, atomic, other. These counters include all callers. Signal parsing accepts both 'received SIG...' and 'received signal SIG...' records.

V29 runs a short child before Android. It checks the active 1080x2280 simpledrm route with a fresh ordinary DMA heap buffer. After a successful TEST_ONLY on ABGR8888 it tests the restore configuration, writes fresh RGB bars with a white top and dark bottom, presents them for about 0.9 seconds, then attempts to restore the previous plane. It never reads existing pixels. Its DRM and heap calls are excluded from the Android counters. kmsstep: 0 unavailable/child error, 1 card, 2 PRIME import capability, 3 atomic client, 4 active plane and properties, 5 heap allocation, 6 import, 7 ADDFB2, 8 TEST_ONLY, 9 pass. kmserr is errno. kmsfmt: 0 unknown, 1 ABGR8888, 2 XRGB8888. Passing does not verify Adreno or an Android HAL.
The RAM-only data and secnvm subdirectories use the floral fs-stage modes earlier. The original fs actions and service barriers remain. No access decision is changed. perm tracks qseecomd permission errors as three nibbles (inode/DAC, device cgroup, LSM); bits per nibble are block, char, directory, other. auditkind summarizes qseecomd-related AVC text in stream.h order; absence is inconclusive. These summaries are cumulative and do not prove which call terminated a process.

V29 registers the top-level floral SoC platform device as soc to match the installed UFS partition paths. DT paths remain /soc@0. No security policy edits, raw disk writes or changes to the block guard. Verify pwr=7 and compare oe0/opok, perm and auditkind.
show=0 no report, 1 original plane precheck, 2 fill and sync, 3 blocking commit, 4 fence check, 5 fence passed but restore failed, 6 fence and restore passed. showerr and restoreerr are separate errno fields. A successful in-kernel commit does not prove visible pixels. This uses CPU-written buffers, independent of Adreno and SurfaceFlinger.
