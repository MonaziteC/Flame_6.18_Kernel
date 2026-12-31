# Flame F25 R11: Venus HFI4 session lifetime and fixed H.264 native probe
Source-only diagnostic patch over the exact F25 R10 ACK 6.18.39 Venus overlay.
This is Qualcomm SM8150 IRIS1/VPU5 hardware through the Venus driver; not the Iris driver.
H264-only, nonsecure, root-only MMAP native test. No Android C2 permission/advertisement,
hardware encode, secure-buffer changes, or other device drivers.

Patch SHA256:
`797feacc2c0d5354622a06dc03d7944414a187314dddfff2d87e09fcd159f6aa`.
Independently source-reviewed by three peers at this exact SHA.

## Problem and actual evidence
The preceding R10 diagnostic reached real stock firmware HFI startup with queue
profile 456, exposed the real decoder, accepted negotiated H264/NV12 formats,
four queued AUs and OUTPUT STREAMON. The probe then immediately misclassified
nonblocking DQEVENT ENOENT as fatal. Its cleanup took about 1.014s and logged two
real release=-EIO messages. This evidence does not establish the cause of the
timeout, nor does it establish a decoded frame. Independent actual-source review
found a viable cycle: the synchronous FLUSH caller can hold inst->lock while
the HFI threaded interrupt processes SOURCE_CHANGE and also waits for inst->lock,
so FLUSH_DONE behind it cannot dispatch.

## Repair
Copy the initial validated HFI event and error into a bounded per-session slot
under a short spinlock, schedule a worker, revalidate epoch/live/state and stop
fence under inst->lock; never wait on this mutex in the IRQ event callback.
The initial fixed-size H264 event is the only supported sequence change; unsupported
DRC, duplicate/unexpected event, and malformed/unsupported property are explicit
errors. Reject actual non-8-bit depth, record missing depth as unverified.
No stale worker or IRQ callback may use deleted session/buffer software state:
detach lookup, synchronize IRQ, cancel work before destruction. Arm before first
actual ETB; invalidate on stop; no same-open restart.

On first STREAMOFF preserve the first negative and attempt actual HFI FLUSH,
STOP, RELEASE_RESOURCES, required UNSET and END; only matched exact successful
END is an END proof. Abort, confirmed PAS shutdown, and retained-resource
quarantine are distinct outcomes. Preserve pinned DMA if PAS may remain live.
No repeated HFI on subsequent close/REQBUFS; sticky failed transactions return
the error through STREAMOFF/REQBUFS wrappers, not false success. Never-opened
capability-query sessions issue no HFI/PM and do not report END. Exact stock
HFI4 STOP, RELEASE, END and ABORT replies are 16-byte packets; match actual
message types and session, prevent stale completions. System-suspend and
load-time research gates remain unchanged.

## Host tests
From the source-only folder, apply the patch against the existing exact R10
Venus-patched kernel (use `patch --dry-run -p1` first). Then run:
`python3 fixture.py /path/to/kernel/drivers/media/platform/qcom/venus`.
The fixture extracts actual source functions, compiles with host ASan/UBSan and
exercises the source worker/event epoch, real wait-helper control flow, release
outcome/first error/actual END only, and sticky ioctl wrappers against simulated
transport outcomes. On a ptraced test runner, use `ASAN_OPTIONS=detect_leaks=0` (ASan and UBSan still active). It does not power hardware, invoke SCM, or emulate
Qualcomm firmware; actual first frame and EOS remain device acceptance gates.

References: ACK 6.18.39 g3dd93d5f1d92, and Google stock Coral kernel source
6ef255005ceaae118d35fba8585de7ba1d4d5efb
(drivers/media/platform/msm/vidc/{vidc_hfi.h,vidc_hfi_helper.h,hfi_response_handler.c}).
Existing kernel files retain their original licenses. No stock proprietary
firmware or locally extracted vendor binaries, user/device logs, or build ELF
are present here.
