# Flame R11 native Venus probe research candidate (offline only)

This independently rebuilds the userspace native test, not the kernel, firmware, vendor or Android MediaCodec stack. Do not deploy this candidate independently or retry an already-attempted boot. It is intended for a jointly reviewed R11 kernel/host integration with a real firmware END-ack teardown gate. No phone action occurred during this work.

## Evidence and changes

The Linux 6.18 ACK nonblocking event dequeue path `drivers/media/v4l2-core/v4l2-event.c:35–37,59–65` returns `-ENOENT` on the empty event list; `v4l2-ioctl.c:2746–2751` forwards `O_NONBLOCK`. This is distinct from `VIDIOC_DQBUF`, which returns EAGAIN when empty, and returns EPIPE only after a CAPTURE LAST. The real initial no-event response is not a decoder failure. The old userspace test's EAGAIN-only check aborted immediately. The real test got as far as `QUERYCAP`, H264/NV12 ENUM/S_FMT, four coded QBUFs, and OUTPUT STREAMON; it did **not** receive a source-change event or decoded frame before that abort. A separate kernel cleanup failure is being fixed separately; a successful userspace close is not proof of firmware teardown.

* Only `VIDIOC_DQEVENT` accepts ENOENT or EAGAIN as an empty queue; neither is progress. Existing poll/8-second no-progress/30-second logical/45-second hard timeout remains. Other ioctl ENOENT/EIO and pre-LAST EPIPE remain errors.
* As required by ACK `Documentation/userspace-api/media/v4l/dev-decoder.rst:356–369`, recycle real returned OUTPUT buffers before SOURCE_CHANGE too, never exceed the allocated queue or original 24 AU stream. STOP remains one explicit command after all 24 AUs are submitted and CAPTURE is streaming. No fabricated event, buffer or timestamp.
* CAPTURE's driver-reported 1–32 minimum is honored, extra buffers are clamped to the existing MAX_BUFS=32. V4L2 plane `bytesused` includes `data_offset`; true empty LAST does not add a picture. Invalid offsets, empty non-LAST, damaged/short frames, extra source-change, missing EOS or LAST, lost node, and wrong content fail closed.
* Both successful STREAMOFFs precede either REQBUFS(0); both process mappings are released, then allocations on success. If explicit stop/unmap/free fails, stop further explicit release ioctls, close and retain failure. After closing, same boot, Enforcing and exact physical HFI_READY state for the actual profile must still hold before `cleaned=1`. The future host must independently establish real END-ack success and absence of firmware/kernel release error while verifying the same boot/current system_server identity. No new automatic module operation, firmware reset, policy change or retry is enabled by this code.

## Reproduce offline

The exact NDK is r28c `28.2.13676358`, target API34 ARM64. From this source directory, with NDK, native C compiler, ffprobe and readelf available:

```
export ANDROID_NDK_HOME=/path/to/android-ndk-r28c
sh build.sh
cc -std=gnu11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer test_mock_v4l2.c -o test_mock_v4l2
# LSan is not supported under this execution sandbox's ptrace; ASan/UBSan active.
ASAN_OPTIONS=detect_leaks=0:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ./test_mock_v4l2 fixture.h264
python3 verify_offline.py
```

The included 16,389-byte fixture is an original procedural test pattern generated for this project, 320x192 H264 AnnexB baseline, 24 AUs, 8 fps, no B frames and no audio. No protected user data or media. The exact original fixture is reused; do not regenerate it on-device. `fixture_manifest.json` and `fixture_expected.h` bind its expected luma means for each frame. Host fixture decoding/metadata verification is offline only and never a substitute for actual hardware output.

## Frozen candidate evidence

* Source `venus_probe.c` SHA256 `c630e48400f0ec8e4d4c74634a81a5d79b466b4ec558ed867d8b241c65c7a514`.
* Target ELF 33,640 bytes SHA256 `246c2208a0c1f9a999a7b4ba5ebd7fbcf7b17ccb3e90243ccc9729405f3c2e1e`; ARM64 PIE/NX/RELRO/NOW, only Android libc/libdl dependencies, no MediaCodec/software codec imports. Target bytes are an independent build result; no proprietary binary is included in the source whitelist.
* Original fixture SHA256 `57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd`.
* 22/22 offline ASan/UBSan mock trials passed, including delayed first source/EOS with actual errno ENOENT and pre-CAP POLLERR, wrong event errno, wrong DQBUF errno, pre-LAST EPIPE, missing event/last, invalid payload offsets, wrong timestamps, short/damaged content, 32 CAP minimum, EINTR/poll loss and stop/REQBUFS/close failures. Explicit mock mapping accounting checked every trial. A passing decode subroutine in the intentionally bad timestamp/cleanup fixtures is not a passing final result; `main()` has separate strict PTS and cleanup gates. This is solely control/state-machine test evidence, **not hardware decoding**.
* `source.sha256` whitelists only original/public candidate source, generic synthetic fixture/manifest, patch, and offline evidence. Do not add user logs, vendor/kernel images, reference binaries or unchanged R10 release files.

The next actual full test must prove 24 submitted/consumed, 24 real captured pictures, 24 matching luma and timestamps, one actual resolution source-change, explicit STOP, LAST and EOS, no V4L2 error, successful kernel END teardown, exact post-close core status and same boot/system_server throughout. Native output does not itself prove Android Codec2, camera RAW or SSC stability.
