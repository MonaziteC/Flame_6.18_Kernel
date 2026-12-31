# Flame F25 Camera/SSC R7
R6 real hardware confirmed 37 listed sensors and six physical sensor event streams; orientation, light and pickup events verified. The old verifier's normal empty-queue -1 was an instrumentation bug, not proof of I/O failure. The GCam EGL permission workaround was genuinely executed; app later failed in preview-size selection before opening a camera session. R7 candidate changes three files relative to R6 vendor (gate, libdrm, camera HAL); retains physical SSC path, libcamera, listener, init and CIL. Seven changes relative to original R5 vendor; use the exact pinned R5 image. No system modifications, physical persist writes, extra SELinux allows or audio changes. CHRE/Oslo research deliberately not installed.

* New kernel release 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7. Exact F25 R2 ACK tree, same configuration, pinned toolchain clang/LLD 19.1.7/pahole 1.30. Build in separate output, preserve original local signing identities privately (not included). Export table byte identical, unchanged DTB, 97 in-tree plus 8 RAM modules match release and every imported CRC.
* Camera: actual 1024x768 PRIVATE and related size generator, true configure + crop/scale/JPEG path, no fake capabilities; real FPS template uses actual single 18 FPS pair. Offline tests only. No claim actual camera preview/frames until hardware.
* DRM: preserve R5 ELF and normal privileged startup behavior; small proven-in-emulation app-only enumeration fallback.
* SSC: retain working SUID discovery, remove nonessential early pre-HAL raw QMI test. Preserve real Android data. Collector corrects the probe empty queue, isolates crash buffers.

Build from the already-applied R2 source/checkpoint, copying its .config into a new output. Use the documented pinned dependencies in R2 reconstruction; if working on a copied existing output, always specify the new O path explicitly:
    make -C "$ACK" O="$OUT" ARCH=arm64 LLVM=1 LOCALVERSION=-g3dd93d5f1d92-dirty-f25-r7 olddefconfig
    cmp "$R2_OUT/.config" "$OUT/.config"
    make -C "$ACK" O="$OUT" ARCH=arm64 LLVM=1 LOCALVERSION=-g3dd93d5f1d92-dirty-f25-r7 -j6 Image.gz qcom/sm8150-google-flame.dtb modules
    make -C "$ACK" O="$OUT" M="$EXT" ARCH=arm64 LLVM=1 LOCALVERSION=-g3dd93d5f1d92-dirty-f25-r7 -j6 modules
    python3 build/verify-r7-modules.py --old-out "$R2_OUT" --out "$OUT" --ext "$EXT" --report module-abi.json
Then use boot/repack-r7.py and independent boot/verify-r7.py on the exact R6 RAM kit and rebuilt outputs. Legacy 4.14 vendor modules are not force-loaded or relabeled as 6.18.
For vendor build use locally built payloads and add each absolute local source path to a copy of build/payload-lock.json. build/assemble-r7.py verifies pinned R5 image, paths and payloads; make-delta and the two whole-filesystem audits check reconstruction and preserved metadata. A fresh ext4 assembly may have different timestamps; published delta reconstructs the exact delivered image. No original proprietary vendor images, binaries or user APK included.

Test candidate only: 37 prior R6 sensors real, camera fixes R7 offline. Boot stability, real CameraService connection, viewfinder, still capture and full sensor stimulus require R7 hardware.
