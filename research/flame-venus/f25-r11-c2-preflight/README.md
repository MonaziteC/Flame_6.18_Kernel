# Flame Venus Android17 C2 preflight, dormant source only

**Do not enable in R11. Do not install/declare/register an HAL or advertise
codec support.** The R10 native V4L2 trial reached exact physical decoder
node, real HFI readiness, S_FMT, four compressed QBUF and STREAMON. Its first
nonblocking DQEVENT returned ENOENT and the probe aborted; physical decoded
frames and END remain unproven. STREAMOFF returned 0 after ~1014 ms while
kernel logged release status -5 twice. This is not teardown success.

## Actual source changes

Patch `0001-c2-preflight-r11.patch`, SHA256
`c109a5bb044688e5dfead14eeb24dfb2f498ebc9fe749c691e28bcd57f7fb9fa`, applies
only to the prior reviewed `f25-venus-c2-mmap/upstream` overlay (AOSP
v4l2_codec2 base af9fcc0819b689786af44c2711320414b29b01a3 plus previous
79c6cf47… patch). Ten original files are byte-pinned by prepare.py. The
previous evidence gate file is separately pinned and unchanged: `kVerified`
is immutable read-only false, geometry/codec/node fields empty. The new
patch contains neither vendor ELF bytes nor kernel/device/test data.

- Actual ACK6.18 `drivers/media/v4l2-core/v4l2-event.c:35-37,64-65` returns
  -ENOENT for an empty nonblocking event list. Accept precisely ENOENT or
  EAGAIN from `VIDIOC_DQEVENT`, never classify empty as progress. Other
  errors and DQBUF ENOENT/EPIPE remain real failures. Before SOURCE_CHANGE,
  consume actual completed OUTPUT and refill; after real single valid
  SOURCE_CHANGE enforce G_FMT NV12, actual geometry/stride/crop and count.
  Clamp min+4 CAPTURE request to 32, accept actual count only if meets real
  minimum; no fake source event or fabricated frame. Real EOS+LAST, input
  completion, expected frames and copy are all retained, and drain pending
  before SOURCE_CHANGE now excludes further requests/duplicate drain.
- `V4L2Decoder::closeSession`: cancel callback generation/clear held capture
  refs, stop both queues with first failed stop halting further explicit
  firmware ioctls, check **both** local MMAP unmaps with no live client
  references before either REQBUFS(0), reject either unmap failure, check
  actual first and last REQBUFS(0), then close. No retry after error. Device
  forget path prevents destructor reissuing firmware operations. The V4L2
  queue keeps partial MMAP allocation bookkeeping instead of prematurely
  REQBUFS(0) while another queue can stream. Kernel owns uncertain DMA,
  userspace does not claim generic close() success as HFI END proof.
  Close hardware before joining independent graphic block fetch worker.
- `VideoDecoder::stop()` returns sticky teardown status. Actual component
  stop/release joins accepted owner-sequence teardown and returns real
  non-OK on prior/current failed END. True aborted flush works go to
  abandoned-work return, not C2_OK. Failed start cleans partial decoder and
  worker; rejected task post never waits on unsignalled stack event. Listener
  lifecycle lock prevents competing stop/release invalidating accepted work;
  queue retains work until accepted PostTask, restores caller ownership on
  rejected post; flush/drain return non-OK if post rejected. Retry state is
  per VideoFramePool, and failed initial fetch/tick post is explicit failure.
- Native kernel counterpart REQUIRED: exact A4 source-only R11 lifecycle
  patch 797feacc… makes initial SOURCE_CHANGE callback copied/deferred with
  generation/lifetime and real FLUSH/STOP/RELEASE_RESOURCES/UNSET/END, sticky
  real errno visible through STREAMOFF/REQBUFS(0), no repeated commands on
  terminal release, no fake success from PAS shutdown/ABORT. No C2 opt-in
  expansion included in R11. Source checks do not prove real HFI behaviour.

## Why no same-boot Android MediaCodec C2 in R11

This is a concrete framework boundary, not a missing kernel permission.
The exact PixelOS seventeen public `PixelOS-AOSP/android_frameworks_av`
`media/codec2/hal/client/client.cpp` blob cc3a1c4e01e918616a3185dde6175a9dfacd39fc
implements declared service enumeration from `listManifestByInterface`
(2775), process-static `GetServiceNames` (2832–2835), blocking HIDL
`getService` (2902–2908). Its `Cache::getClient` explicitly blocks indefinitely
for a declared but absent service (259–270); `getTraits` permanently caches
initial successful list (`std::call_once`, 284–303; also ListComponents 3050+).
Actual API37 libhidl `transport/ServiceManagement.cpp` (981–1002) rejects
`registerAsService` if VINTF transport is not declared. Therefore declaring
an unregistered disabled C2 service on the R11 boot can stall the global
MediaCodec list, and registering an empty placeholder first may permanently
cache absent traits. Neither is acceptable: ordinary media/sensors must boot
normally, and neither service/codec is to register before physical native
proof. Late dynamic VINTF overlays or framework/cache restart are unapproved
and unproven; no Android system modifications or policy bypass. A root-only
runtime gate alone would not fix this. Do not stage R11 active VINTF/rc/XML
or replace the stock encoder/codec. R11 uses native root-only V4L2 hardware
proof; actual public MediaCodec output is a separate later acceptance step.

## Validation and remaining limits

- 22 host cases run the actual revised V4L2Decoder.cpp under ASan/UBSan, mock
  driver/C2 boundaries intentionally synthetic (no hardware claims). They
  cover normal EAGAIN, delayed real-model ENOENT before/after source, event
  I/O and DQBUF ENOENT failure, duplicate source, bad input/copy/frame,
  min32, duplicate/pending drain, nonzero-offset empty LAST, missing
  LAST/EOS, reject task post/late callback, first STREAMOFF failure (no next
  stop or free), both unmaps checked, either REQ0 failure (no retry), either
  unmap failure, and sticky stop failure. Exact EOS/real frame requirement
  preserved. Mock boundaries are *not* actual Android or kernel results.
- Five changed real target translation units passed Clang21 syntax-only
  with API37 Android Codec2/HIDL1.0 and official libchrome e121 headers,
  platform libc++ and exact prior Android dependency roots. Full isolated
  disabled C2 target compile/link is separately recorded if successful.
- Peer review A1/A6 source checks addressed first-stop short-circuit, pending
  callback/lifetime, checked unmap order and task ownership. Remaining
  real binder/allocator/thread execution is not established: synchronous
  `fetchGraphicBlock`/binder can block, Thread::Stop joins, accepted tasks
  can stall, framework stop/reset/flush deadlines may be shorter than HFI
  failure timeout; same-decoder-thread reentrant lifecycle must be excluded
  or guarded. No claim of a fully bounded HAL. `DecodeComponent`/pool
  changes compile with real headers but mock tests cover the decoder pump,
  not full Binder lifecycle; test real C2 work/flush/stop+allocator and no
  concurrent clients before any real registration. Current C2 fixed fixture
  uses separate CSD, CPU mapped GraphicBlock, arbitrary correlation tokens,
  exact proven profile/level and geometry; actual CSD/mapper/color metadata
  and PTS behaviour must be physically tested. No guessed size/HEVC/encoder
  caps or GCam disable.

Reproduce source and host tests (from here, with prior overlay sibling):

```
python3 prepare.py
bash run-host.sh
sha256sum -c SOURCE-SHA256SUMS
```

Target proof uses previous public `build-c2.py`/`link-vendor.py` with exact
pinned official e121/589c/5dac static implementation archives restored in
prior source-only work; no system libchrome/libevent or fake stubs. Only
same candidate source, authorized already-local DSO bytes, target ELF
non-deployment check. Vendor linker namespace, seccomp and real service
startup are still untested on device: even a fully linked ELF cannot be
called usable Android hardware decoder.

Public whitelist exactly paths in SOURCE-SHA256SUMS (GPL/BSD/public
source patch, generator, host test source, notes). No generated work tree
required; prepare regenerates. No native log capture, user APK, firmware,
proprietary DSO, compiled service or key in this whitelist.
