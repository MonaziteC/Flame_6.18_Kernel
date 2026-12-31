# Flame RAW sensor timing: read-only CSID/VFE observer, independent candidate

**Frozen patch:** 0001-flame-csid-vfe-timing-trace.patch
SHA256 4361beb4dc06fb123f5b961fd7fa930c87f3c419e495147af7fbe2d414101d84.

Reviewed by agents 5 and 6 for the diagnostic-only scope. Not an SOE implementation, not a RAW gate, not deployed or phone-tested. Existing R7/R8 and frozen current Venus build are untouched. Integrate only into a separate authorized camera source overlay after the frozen Venus full build, not into its workspace mid-build.

## Origin, exact source scope

Actual ACK6.18/R7 archive (build release 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7 plus project patches):
camss.c resources choose CSID gen2 and VFE ops170 on SM8150. The actual VFE17x WM_DONE is camss-vfe-17x.c:540–565 in original; common vfe_buf_done similarly assigns ktime_get_ns at buffer completion. camss-video.c:735 MONOTONIC timestamp flags; no SOE flag was set. Existing VFE SOF handler is nop and its IRQ decode is not relied upon. Original CSID gen2 configuration already sets timestamp enable and POST_IRQ strobe (camss-csid-gen2.c:281–291). No new IRQ masks or register writes here.

Google stock source aosp-mirror/kernel_msm revision 6ef255005ceaae118d35fba8585de7ba1d4d5efb:
- arch/arm64/boot/dts/qcom/sm8150-camera.dtsi:710,782,856,918; SM8150 CSID175 full and lite175, v2 camera DTS remains CSID175.
- drivers/media/platform/msm/camera/cam_isp/isp_hw_mgr/isp_hw/ife_csid_hw/cam_ife_csid175.h:128–135,169–176,211–218 exact full RDI current/previous SOF, EOF 64-bit QTimer register pairs. Full RDI0 base 0x390, RDI1 0x490, RDI2 0x590. Current SOF +0/+4, previous SOF +8/+12, current EOF +16/+20, previous EOF +24/+28.
- cam_ife_csid_lite17x.h:48–55,91–98,135–142,179–186 exact lite RDI base 0x290 + 0x100*n, four paths.
- cam_ife_csid_core.c:40–46 QTimer 19.2MHz, 2503–2590 uses current SOF register high+low and converts ticks ×10000/192 ns; downstream maps relative QTimer deltas to a boot timestamp. This does not prove CSID SOF is the optical exposure start. Our sample keeps raw ticks; no guessed absolute clock origin.
- cam_ife_csid_core.h:95–103 POST_IRQ strobe definition, and :58–66 input/frame-drop/subsample SOF bits. No speculation about VFE SOF interrupt bits.

6.17 Coral reference HemangKumawat/omarchy-mobile-coral main at b7490b47fad22d62d87c1566a769741ca15e245e:
camera 022-camss-csid-gen2, 029-camss-vfe-17x, 030-camss-vfe, and series coral-fec40357/0010 contain no SOF/timestamp fix. They help confirm the streaming interface, not timing semantics.

Six modified origin files with exact original SHA in origin.sha256 and two new headers:
1. Makefile — extra source include path for define_trace.h; unchanged CAMSS Kbuild targets.
2. camss-csid.h — private per-device timing spinlock, powered/stream masks and read helper declaration.
3. camss-csid.c — tracks power and active streams in existing enable/disable lifetime; invalidates under lock before clocks off.
4. camss-csid-gen2.c — read-only stock hardware latch registers, 3 high-low-high attempts per value, up to two double-full-set snapshots. Exact CAMSS_8150/gen2, valid full(0–2) or lite(0–3) RDI, powered and active mask required.
5. camss-vfe.h — private per-output diagnostic CSID binding and previous pair state.
6. camss-vfe-17x.c — bind actual enabled VFE->CSID source-pad path and actual google,flame-imx363 sensor only on floral-sm8150/RDI and only when tracepoint enabled before streaming. Clear binding before disable/error. VFE WM_DONE captures real buffer sequence and **unchanged** original EOF-monotonic timestamp; route/latch sample is separate. Move invalid WM map dereference after bounds validation.
7. camss-flame-timing.h — new diagnostic pair classification, host-tested, no exposure assumption.
8. camss-flame-timing-trace.h — new tracepoint camss_flame:rdi_timing, copies numeric sample only; no user image/pixel data.

candidate-files.sha256 lists exactly these final files. To check origins against an independent source tree:

    cd "$ACK/drivers/media/platform/qcom/camss"
    sha256sum -c /path/to/f25-raw-timing2/origin.sha256
    cd "$ACK"
    git apply --check /path/to/f25-raw-timing2/0001-flame-csid-vfe-timing-trace.patch

No config, DT, user-space ABI, V4L2 ioctl, mode/exposure programming, sensor power settings, existing timestamps or exported runtime permission changes. Private CAMSS struct layouts change, so rebuild all CAMSS objects in the new experimental kernel. CONFIG_VIDEO_QCOM_CAMSS=y and CONFIG_TRACEPOINTS=y already in actual R7. New helper is internal (not EXPORT_SYMBOL); arch_timer_read_counter is actual R7 exported symbol. Default-off trace has no new MMIO reads or new IRQ enables; only minor private memory/lock bookkeeping and trace static-key branch. No claim it has zero execution cost or no real hardware effect if enabled. ON may perturb IRQ latency: bounded MMIO read latency must be measured; monitor camera rail faults, drops, CAMSS errors/AVC and known unaffected audio/SSC. If any regression, leave event disabled and stop experiment; stable R7 never changed.

Lock order: VFE output_lock -> CSID flame_timing_lock for observation. CSID power/stream path only uses its private timing lock and invalidates before hardware power-off, no reverse VFE lock acquisition; VFE unbind clears before disable even on errors. Trace emission occurs after VFE output lock released but before vb2_buffer_done. Sensor graph is resolved once in process context while streaming. No cross-block reads if unpowered or inactive.

## Build and offline checks

- Three modified CAMSS C objects compiled LLVM19 -Werror against actual prepared R7 .config / headers; then **all 24 CAMSS objects** compiled and combined into a single ARM64 relocatable compile-only aggregate using ld.lld -r. No vmlinux or boot image, no device load. Baseline .config, Module.symvers, six source files remained SHA-identical. git apply --check succeeded without applying patch.
- test_timing.c uses precisely the shared inline pair algorithm: 14 host boundary states under UBSan (zero, first, contiguous, next-SOF, stale, gap, invalid latch order, sequence wrap, counter reset, max u64).
- analyze_timing.py + test_analyze.py parse local CPU/CSI trace evidence, require complete fields, exclude stale/invalid/missing observations and use differences of deltas. Synthetic trace tests pass; no empirical phone data used.
- Rebuild all CAMSS objects in the actual independent camera kernel, then new full ABI/ram boot checks; compiled against R7 only is not proof of real kernel image/runtime. Real health verification is later.

Example compile-only in a copied CAMSS source directory (where Makefile and headers are already patched):

    make -C "$ACK" O="$ACK_OUT" M="$ISOLATED_CAMSS" ARCH=arm64 LLVM=1 KCFLAGS=-Werror \
      camss-csid.o camss-csid-gen2.o camss-vfe-17x.o
    objects=$(grep -E '^\s+camss.*\.o' "$ISOLATED_CAMSS/Makefile" | awk '{print $1}' | tr '\n' ' ')
    make -C "$ACK" O="$ACK_OUT" M="$ISOLATED_CAMSS" ARCH=arm64 LLVM=1 KCFLAGS=-Werror $objects
    (cd "$ISOLATED_CAMSS" && ld.lld -r -o camss-combined-compile-only.o $objects)

    cc -std=c11 -Wall -Wextra -Werror -fsanitize=undefined -o test_timing test_timing.c
    ./test_timing
    PYTHONDONTWRITEBYTECODE=1 python3 test_analyze.py

## Single authorized future joint device trial, not performed here

Keep current existing video userspace metadata gate false throughout. First check experimental RAM boot stable, current audio and SSC data, camera provider health in default trace-off. Then use only one small trace instance so no global trace settings or existing trace buffers are changed. Need existing authorized adb root and existing tracefs access; SELinux remains Enforcing. Do not mount tracefs, setenforce, widen policy or alter physical persist if unavailable. On Windows PowerShell, these commands can be packaged into one controlled acquisition; run trace setup **before** STREAMON.

    .\adb.exe root
    .\adb.exe shell 'getenforce; getprop sys.boot_completed'
    .\adb.exe shell 'T=/sys/kernel/tracing; [ -d "$T/instances" ] || T=/sys/kernel/debug/tracing; I="$T/instances/flame_raw_timing"; [ -d "$T/instances" ] && [ ! -e "$I" ] && mkdir "$I" && [ -w "$I/events/camss_flame/rdi_timing/enable" ] && echo 512 > "$I/buffer_size_kb" && echo 1 > "$I/events/camss_flame/rdi_timing/enable" && echo 1 > "$I/tracing_on"'

Do the controlled camera diag test below, not public GCam RAW mode. Use the same boot, same fixed mode, rather than separate rollback cycles. Stop recording promptly after the planned groups:

    .\adb.exe shell 'T=/sys/kernel/tracing; [ -d "$T/instances/flame_raw_timing" ] || T=/sys/kernel/debug/tracing; I="$T/instances/flame_raw_timing"; echo 0 > "$I/tracing_on"; echo 0 > "$I/events/camss_flame/rdi_timing/enable"'
    .\adb.exe shell 'T=/sys/kernel/tracing; [ -d "$T/instances/flame_raw_timing" ] || T=/sys/kernel/debug/tracing; cat "$T/instances/flame_raw_timing/trace"' | Out-File -Encoding utf8 .\Flame-Camera-Timing.txt
    .\adb.exe shell 'T=/sys/kernel/tracing; [ -d "$T/instances/flame_raw_timing" ] || T=/sys/kernel/debug/tracing; for f in "$T"/instances/flame_raw_timing/per_cpu/cpu*/stats; do echo "$f"; cat "$f"; done' | Out-File -Encoding utf8 .\Flame-Camera-TraceStats.txt
    .\adb.exe shell 'T=/sys/kernel/tracing; [ -d "$T/instances/flame_raw_timing" ] || T=/sys/kernel/debug/tracing; rmdir "$T/instances/flame_raw_timing"'

Trace event is numeric: vfe,line,wm,csid,rdi,seq,pair,err,vb2_eof_mono,host boot/arch counter read brackets, hardware current/previous SOF/EOF raw QTimer ticks, candidate SOF/EOF. pair=0=no read,1=invalid,2=first,3=stale,4=gap,5=contiguous candidate. Exclude 0,1,3 and do not bridge 4 or trace overruns for continuous calculations. No event when trace enabled midstream: bind is only at stream setup. Match user-space diag by **actual RAW capture buffer.metadata.sequence and captured EOF monotonic ns**, not request.sequence; require both preview/raw share same capture. Counter epochs are not proven equal: compare slopes/deltas; don't directly subtract absolute CPU counter from CSID latch or pretend EOF=SOE.

Minimal data groups, one stable mode and one continuous trial:
1. Static, evenly illuminated optical target, fixed analog/digital gain, AE disabled in explicit diag pathway, constant short exposure. Capture ~15-20 frames; retain only numerical sequence/EOF/RAW average or selected aggregate statistics (no photos needed). Confirm route, bit depth, no drops, current/prev chain, monotonic host times.
2. Repeat at 2–3 VTS settings during same stream, each 15–20 frames. Keep exposure short relative to shortest VTS, record actual capture sequence, actual requested register/programmed frame length and write/readback if supported, no out-of-band I2C probe. Infer line time slope delta-measured-SOF-period/delta-programmed-VTS and validate linearity; compare to declared pixel_rate and line length model. Merely reading cached V4L2 control is not proof of immediate applied value.
3. Fixed VTS/gain; exposure staircase across two or three non-saturating values, 15–20 frames each. Record explicit request id, control write timing/result if available, RAW/preview actual V4L2 seq/timestamp, aggregated brightness. Determine actual exposure application frame delay rather than assuming libcamera's 2-frame delayed-control value. Do not use request seq directly as captured seq. Proper sensor register latch and write timing trace may be a separate reviewed sensor patch later; current observer adds no I2C.
4. Stop/restart once, still same boot; verify new sequence, no stale latch use, health/audio/SSC stable.

Critical nominal timing discrepancy: actual IMX363 driver 636MHz LINK_FREQ explicitly uncertain, factor4 -> reported PIXEL_RATE 508.8MHz, PPL8832,VTS3136 -> ~54.44ms (~18.37Hz), despite mode label 30FPS. Therefore even line time/exposure range model is not a measurement. Actual VTS multi-step cadence must calibrate this.

Absolute Android SENSOR_TIMESTAMP denotes start of exposure of first row: CSI SOF is bus readout framing after first-row integration and internal FIFO/serializer delays. Even a verified SOF matched to buffer and calibrated applied integration length are insufficient for absolute SOE unless documented sensor timing or optical first-row edge calibration establishes the residual offset, clock domain (BOOTTIME if claiming REALTIME), and error bounds. A synchronized optical edge / photodiode or verified vendor sensor strobe path can be later investigational evidence; no assumption or fake timestamp. Current observer deliberately keeps original EOF and FlameTimestampIsStartOfExposure=false. Never open RAW gate on pair=5 alone.

Local postprocessing:

    python3 analyze_timing.py ./Flame-Camera-Timing.txt
    # Only for a genuinely constant programmed VTS segment:
    python3 analyze_timing.py ./fixed-vts-segment.txt --vts 3136

Privacy: numeric diagnostic output only, no frame bytes, audio, messages, credentials or persist contents. Keep resulting device logs solely in user's local test kit/authorized private conversation as needed; never publish real test logs, user data or vendor blobs. Source-only sync may include this README, frozen patch, origin/candidate SHA files, test_timing.c, analyze_timing.py, test_analyze.py. Do not copy any .o, synthetic binary, actual logs or entire workspace directory into public repo.
