# Flame SLPI: finite actual short QCCI DATA transport candidate

Status: **source-only candidate, host fixture and static review**. Not compiled
into an AArch64 kernel in this handoff; not physically tested. Not a claim of
R10 incident root cause or complete sensor recovery. This is a follow-up to
R10's independently established Qualcomm nonblocking real-credit ABI fix.

## Independently established defects and scope

On actual R9/R10 vendor QRTR QCCI, sendto uses MSG_DONTWAIT and errno=11
is special: QCCI maps it to busy (-21) and waits for a legitimate
zero-length credit datagram. Actual ENOBUFS/ETIMEDOUT/EBUSY/EMSGSIZE map to
generic transport failure (-16); ENODEV/EHOSTUNREACH map to (-2). In the
R10 ACK kernel, QRTR SMD xmit calls rpmsg_send synchronously. GLINK
__qcom_glink_send(wait=true) repeatedly requests missing remote intents,
and qcom_glink_tx's FIFO loop ignores its 10-second wait_event_timeout
return, potentially waiting forever. The actual low-level remote intent
denial can also return EAGAIN without sending the QRTR DATA packet; that
cannot mean a registered QRTR watermark credit. These source/ABI
discrepancies are real independently of the observed R10 watchdog.

Actual libssc's ssc_qmi_connection::send_request checks protobuf length
<1001 at VA 0x10830; the request struct is 1008 bytes, and the actual sync
QMI timeout is 2000 ms (VA 0x108b8). Actual SMEM GLINK TX allocation is
16 KiB, with live FIFO length read from SMEM and 8+8 bytes reserved
(glink_smem_tx_avail). A 2 KiB **whole QRTR wire packet** bounds this known
request including headers and padding. No claim that all other services
or inbound indications have this length limit.

R10 proved the new patched watchdog Build-ID was actually used and still
aborted; the retained kernel buffer started after that abort and lacks
pre-abort transport events. We cannot infer whether a QRTR high-watermark,
a GLINK FIFO/intent stall, an actual missing QMI response, or a foreground
sensor retry was involved. The source-only change targets the former actual
transport defects, not an inferred watchdog operation.

## Design

- Keep R10's exact board/physical SLPI GLINK edge legacy-flow gate. A new
  optional callback is held in the *private* qrtr_node; the published
  qrtr_endpoint structure and existing xmit callback are unchanged.
- Activate only for the direct assigned remote node, non-kernel sending
  socket, MSG_DONTWAIT, QRTR DATA, and wire length no greater than 2048.
  Normal blocking/kernel/aliased/large traffic and all other endpoints,
  RPMSG channels, and control messages follow their old paths, including
  real RX RESUME_TX. The GLINK bounded API independently validates
  actual RPMSG endpoint operations, IPCRTR channel, physical DT SLPI
  edge, exact Pixel 4 model/board ID and intentful SMEM.
- A single 1500 ms absolute, wrap-safe jiffies deadline covers endpoint
  mutex contention (sleeping one tick, never spin waiting), a real intent
  request and ACK, and actual FIFO send. This is software's wait budget,
  not a real-time scheduling guarantee. No retry of a DATA transmission.
  If FIFO is too small for the complete aligned frame, return real
  EMSGSIZE before reserving an intent. Larger unrelated traffic is kept
  on the existing path, not truncated or partially transmitted.
- Reserve a real available fitting remote intent under intent_lock; if
  none, send exactly one actual GLINK RX_INTENT_REQ (bounded by same
  deadline) and wait for actual result plus intent arrival. A granted ACK
  alone is insufficient: look up and reserve an actual available intent
  before DATA. Revalidate exact owned intent under the existing lock in
  the atomic FIFO commit. One complete GLINK DATA frame is written with
  left_size=0 and actual peer intent ID, with normal real DSP RX_DONE
  lifetime. A precommit error returns an unchanged valid local intent
  reservation to available state; no data was posted and no success is
  fabricated. No new retry, remote reset or power operation.
- Actual FIFO waiting retains the existing bona fide READ_NOTIF
  notification and RX wake-up, but never restarts the deadline.
  Stop on actual abort/disconnect. Do not commit late after expiry.
- Only low-level EAGAIN *after* selecting the bounded actual xmit is
  translated to ENOBUFS; the existing qrtr_tx_wait HIGH EAGAIN returns
  before this code and retains R10's genuine waiter/credit mechanism.
  R10 qrtr_tx_wait, qrtr_tx_resume, qrtr_recvmsg and qrtr_send_resume_tx
  function bytes are unchanged. Real RX credit must not be silently lost
  because of a new TX timeout; receive-direction credit handling requires
  a separate carefully scoped debt/retry lifetime design before changing
  that path. This candidate does not pretend to cure it.

## Known residual limitations

The actual stock CCI/QMI and sensor operation may still fail independently.
Stock libssc counts consecutive QMI send errors and can request actual SSR
after eleven (reset on success). Returning genuine transport failure may
lead to that existing behavior. No fake datagram, watchdog disable, error
threshold change, or hidden auto-retry is included. A late GLINK intent ACK
has no per-request transaction ID; an actual fitting ownership reservation
prevents false successful transmission, although a late ACK can cause a
false failure. QRTR's existing flow setup/socket locks, API operations
outside the bounded path, legitimate receive confirmations, ordinary
larger packets, and stock HAL reconnect/retry path are not made nonblocking
by this candidate. Real physical operation must still be proven.

## Verification and next evidence

The pinned R10 source baseline (not an older R9 snapshot) is the source
for all 5 patch paths. patch --dry-run succeeds on all five files.
Checkpatch returned 0 errors, 0 warnings (alignment checks only).
The host fixture compiles exact production helper bodies with ASan/UBSan,
simulating kernel surface operations without touching a physical device.
Tests cover actual HIGH EAGAIN unchanged, scoped lower EAGAIN/ENOBUFS,
unchanged true receive-credit route, unchanged large/alias/kernel/blocking
routes, endpoint mutex expiry, one real intent request, actual reserved
intent ownership, remote denial/missing intent, bounded FIFO/deadline,
abort, oversize before commit, stale intent/no write and wraparound.
No kernel compiler was run in this source-only stage. LeakSanitizer is
disabled because sandbox tracing does not support it.

```sh
patch --dry-run -p1 -d /path/to/exact/r10-source < 0001-flame-slpi-qrtr-bounded-data.patch
ASAN_OPTIONS=detect_leaks=0 python3 fixture.py /path/to/patched/r11-source
```

Do not induce SSR or perform repeated separate phone tests. In the next
controlled joint boot, continuously capture kernel and selected Android
main/system/crash/task evidence before the actual ordinary sensor/display
transitions, independently of any host guard status write. Observe the
actual gate and direct remote node; compare with actual unique SSC service
announcement from the real R10 gate. New logs distinguish first actual
bounded userspace DATA path, failed intent request, bounded single TX
failure, and QRTR actual bounded TX errno. Original R10 real full/RESUME
diagnostics remain. Where already authorized and accessible without
security changes, exact qcom_glink trace events can capture only metadata
by remote=dsps/channel=IPCRTR (rx_intent_req, rx_intent_req_ack, intent,
tx_data, rx_done); the compiled kernel config enables these tracepoints,
but actual tracefs accessibility is to be verified. No payload capture is
necessary. A real watchdog tombstone with matching Build-ID, exact sensor
operation and complete preabort chronology is required to attribute a
specific cause. Real continued sensor events and stable Android handles
are required for acceptance, not just failure suppression.

Original upstream paths retain their source SPDX licenses. The added
source and host fixture are GPL-2.0-only. No vendor binaries, user logs,
prebuilt objects, or images are included.
