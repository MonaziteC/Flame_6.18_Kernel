# Flame Venus direct H264 proof — independent source and fixtures only

No kernel/DT/codec test package is built by this work. No partition flash,
module load, binding, sysfs write, reboot, security policy change, remoteproc
restart or persistent calibration write is performed. This is not a hardware
result. The independent experimental kernel and direct DT must first complete
the other agents' reviews. Do not use any old R7 or R8 module.

## Interface agreed with the Venus kernel and DT work

- Keep the known R7/R8 RAM boot kit and vendor intact. R8
  `02-Boot-R8.cmd` references sibling `Flame-R7\kit\Probe.ps1`; both use
  R7 loader SHA 0d59ef26… / RAM 4bdd7444… . The new independent experimental
  kit must use its own new release, rebuilt matched modules and direct DT.
  No auto boot/module enumeration. The actual device starts at
  `/proc/device-tree/soc@0/video-codec@aa00000` disabled, with no
  `/sys/bus/platform/devices/aa00000.video-codec`.
- Only after independent review and separate user authorization, the direct
  gate is manually exercised exactly once with its reviewed `enumerate=1`
  setting. `GREADY` must be the single actual log, no `GFAIL_STOP`.
  Dynamic group number is discovered, never fixed to the historical 29.
  Group must be exclusive to aa00000.video-codec, type DMA, exact
  low/high reserved IOVA [0,0x257fffff] and [0xe0000000,0xffffffff].
  Gate validates fwspec SID 0x2300/mask 0x60 and the aperture in kernel;
  these aren't claimed from a sysfs group name alone.
- Separately reviewed kernel core/decoder manually loaded only after the
  enumeration-only stage passes. Explicit `flame_sm8150_decode=1` and
  one approved `flame_sm8150_qtbl=192` (Raphael) or 456 (Coral header);
  never automatically switch/retry. No encoder/CVP/secure decoder.
  Read-only `/sys/bus/platform/devices/aa00000.video-codec/flame_status`
  must return exactly `HFI_READY_UNVERIFIED_FRAME profile=<chosen>`.
  FAILED_QUARANTINED / FAILED_STOPPED / STARTING / missing marker are not
  acceptable. No further open or hot removal on failure.
- Driver privileges intentionally require an existing user-authorized adb
  root/CAP_SYS_ADMIN session; the script never changes permissions, auto roots
  adb or disables Enforcing. The actual probe independently checks these
  conditions, exact init parameters, boot UUID and physical sysfs path prior
  to creating one per-boot marker and opening any video node.

## Manual sequence (after actual reviewed artifacts exist)

Windows PowerShell 5.1+, platform-tools\adb.exe. The source-only
`candidate-lock.template.json` deliberately has reviewed=false,
missing hashes and no selected profile. The packaging owner must create
`candidate-lock.json` in the reviewed experimental kit directory with all
real SHA256 hashes, the exact new kernel release, and selected profile.
No candidate lock or no review means the experiment script refuses.

The wrapper only reads device state and tracks successful phase/boot ID.
It never boots or flashes anything. Run once per phase in a distinct
experiment RunDir. Use real manual audio playback and motion/rotation
confirmation before passing -AudioOk -MotionOk. Later physical acceptance
must not rely on only flags; collected actual R7 SSC properties, unchanged
ELFs and remoteproc state are additional evidence.

1. Manually boot the known R7/R8 setup with its existing boot script and
   verify stable desktop for at least five minutes. Run:
   `Review-Venus-Sequence.ps1 -Phase KnownBaseline -Serial SERIAL -RunDir <new-log-directory> -PlatformTools <platform-tools-dir> -AudioOk -MotionOk`
2. Manually boot only the new reviewed RAM kit, with initially disabled
   Venus. After five minutes, run CandidateBaseline with same arguments
   and -CandidateDir <reviewed-experiment-folder>. This verifies exact original
   signed Venus firmware hashes and that no Venus device/driver/modules
   already exist. Gate is then a manual separately authorized action.
3. Run Enumerated with same candidate and -ReviewedModules, -AudioOk,
   -MotionOk after the manual single gate. Verifies group, GREADY, unbound
   device, and exact staged module files; do not proceed if failed.
4. Run DecoderReady with same args and explicit -Device /dev/videoN after
   separately reviewed manual core/decoder setup. The reviewed manifest
   selects one profile; true HFI marker/driver/params are checked. Driver
   bind or node alone is NOT hardware decode.
5. Run Decode with same args and -Device /dev/videoN. This is the only phase
   which executes the single-shot native tool. No software decoder called.
6. Only after strict direct-H264 PASS, manually open GCam once and test
   preview/photo; run Camera with -CameraResult preview_photo_ok,
   preview_only, or still_failed and the same actual audio/motion checks.
   GCam success does not imply Android MediaCodec employed Venus.

For read-only device discovery independent of the review wrapper:
`Probe-Venus.ps1 -Serial SERIAL -Discover`.
For reviewed native attempt only, after the same independent prerequisites
and exact approved module profile:
`Probe-Venus.ps1 -Serial SERIAL -Device /dev/videoN -Profile 192 -RunReviewed`
(or approved profile 456; never retry a different one in the same boot).

All stages log locally. Any failure locks the sequence; no repeated load,
reset, force flush, fallback or cleanup of foreign processes. The native
probe commits a secure per-boot sentinel under /data/local/tmp before first
video open; the host also atomically records the boot ID. Both survive a
failure, intentionally. Never delete the marker to rerun the same boot.
Host timeout attempts TERM/KILL only if the recorded PID is still exactly
the test process (full command line, same boot). A possibly stuck kernel
release is explicitly not reported clean; do not rmmod/unbind. Preserve
dmesg/pstore before manually returning to the known stable RAM kit. If
device disconnected, manually recover the stable boot first, then use
Recovery with the RunDir to pull only kernel console/dmesg ramoops logs;
this never clears pstore.

## Native hardware evidence criteria

Original synthetic 24-frame 320x192 8fps H264 constrained baseline AnnexB,
single GOP, exact AUD-delimited access units, no B-frames or audio. Each
frame has unique four-quadrant luma. Host ffmpeg is used ONLY in generation
of this fixture/reference. Android NDK ARM64 executable has no decoder
library: requires physical parent and exact qcom-venus driver, Qualcomm
Venus video decoder card, platform:qcom-venus bus, M2M MPLANE/STREAMING and
H264/NV12. It does:
- subscribe SOURCE_CHANGE and EOS; set H264 OUTPUT and NV12 CAPTURE formats;
- MMAP and OUTPUT queue; wait genuine first resolution event;
- true compose/stride and minimum CAP buffers, map/queue all; stream on
  CAPTURE; nonblocking output/input dequeue and requeue;
- submit each AU, drain with DEC_CMD_STOP, read actual mapped Y samples from
  24 captured buffers; compare to offline software reference with tolerance
  ±6, source event count, actual bytesused/data offset/stride/crop bounds,
  expected timestamps, exactly 24 input completions, EOS and LAST;
- stop streaming both queues, unmap, reqbufs=0, close; final status only
  after cleanup. 8s no progress, 30s logical deadline, 45s hard device
  process alarm, 65s host watchdog. Kernel D-state release remains
  inherently unguaranteed, so fail closed.
Only exact PASS_HW_DECODE + frames/matched/timestamps/input counters all 24,
source=1, real STOP/LAST/EOS, clean queue recovery, same boot and Enforcing,
and available kernel logs with no new relevant faults pass the host gate.
If HW_CONTENT_OK_TIMESTAMP_BAD, direct content was observed but timestamp
contract failed. This is a tiny smoke test, not throughput/1080p/4K,
chroma fidelity or Android HAL proof; no claim that native readiness
alone makes GCam work.

## Offline verification and reproduction

`python3 gen_fixture.py` generates only original pixel data and
`fixture.h264`, metadata/header from software decode reference. Requires
ffmpeg with libx264. `ANDROID_NDK_HOME=<official-r28c> sh build.sh` compiles
Android ARM64 and host selftest. `cc -std=gnu11 -O2 -Wall -Wextra -Werror
test_mock_v4l2.c -o test_mock_v4l2 && ./test_mock_v4l2 fixture.h264`
runs the actual production state machine through a mock ioctl backend:
normal 24 frames, corrupt pixels, buffer error, missing SOURCE/LAST/EOS,
truncated payload, unexpected resolution change, and cleanup failure.
No software/mock result is labeled actual hardware. `python3 verify_offline.py`
audits fixture count, ELF architecture/dynamic linkage/RELRO/NX/NOW, artifact
hashes and source-only control contracts. Actual Windows PowerShell execution
and Android device hardware remain untested on this cloud computer; it has
no PowerShell/attached phone. Source/fixtures only for independent cross review.
