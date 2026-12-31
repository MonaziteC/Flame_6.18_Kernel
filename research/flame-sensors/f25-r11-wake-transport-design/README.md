# Flame SSC wake: real failure paths and bounded source candidate

**Source-only / not deployed.** Corrected R10 ASH still enters its genuine
15 s expiration path. Do not weaken the watchdog or 5 s original post-SSR
abort. No kernel, image, system, persist, sensor capability, calibration or
proprietary binary changed. Source and fixtures await independent review and
compilation; source fixtures are not yet test results.

## Actual R10 evidence and limits

Corrected ASH Build-ID ff3d33d2a84b6cee5ae4cf9ba4222d38 PC 0x4d1c is the
current-deadline expiry lane. Screen wake from doze exactly 20.021 s before
abort agrees with 15 s watchdog + 5 s original post-SSR sleep. This is not
proof of which sensor or guarded operation. Main log buffer begins after
abort; kernel ring also lacks pre-abort data. Named ASH guard, QMI and GLINK
trigger not available. Sensor service wait after death is a separate failure.
Keep user logs private.

Actual R10 catalog sensors.ssc.so and unchanged libssc/QCCI:

* Physical activation entry 0x52354 arms 15000 ms ASH (0x5237c). Calls
  physical activation at 0x523c8 and returns result after stopping ASH.
  Sensor virtual activate is **void** at 0x525dc, normal return always 0;
  std::exception landing pad 0x52700 returns -1. Existing HIDL wrapper
  0x5fb10 accepts -22/-12/-1 and maps other failures to -38
  (INVALID_OPERATION). A naked early return from activate_locked would
  falsely report successful activation.
* ssc_sensor::activate 0x588bc locks sensor mutex +0x1a8. Reset branch
  0x58968 reads atomic +0x10b. Constructs a new real QMI SUID client
  0x58a28, requests actual datatype 0x58a7c (not default-only), waits
  250 ms 0x58b40, destroys client, repeats up to 60 times. 60*250 ms alone
  uses entire 15 s watchdog. 0x58ba4 clears reset unconditionally even on
  no matching SUID. Then tries actual new connection/config (0x58c8c,
  0x58eb0). libssc service discovery can do 8*5 s after runtime QMI error.
  Background ssc_conn_error_cb has a similar 60x loop and clears reset
  0x5ca48 even after rediscovery failure. Derived accelerometer, gyro,
  magnetometer have additional calibration/cleanup; don't reorder blindly.
* send_sensor_config_request 0x59a0c passes sync=false; after normal void
  return activate_locked 0x58ebc sets active. libssc send_request 0x107f4
  tests reconnecting, branch 0x10994 logs and returns without actual send.
  Normal void return is not proof of actual configuration.
* libssc 0x109fc uses per-connection shared response buffer +0x308 for
  async CCI. Callback 0x10060 copies 32 bytes without checking actual length
  w3 or transport status w5. register_resp_cb forwards only optional
  unsigned sensor result, not transaction context. Sync path also returns
  void with optional result callback; switching sync=true alone does not
  establish successful QMI/SNS config.
* Vendor CCI MSG_DONTWAIT EAGAIN maps -21 (busy, true RESUME_TX needed).
  ENODEV/EHOSTUNREACH map -2, others including ENOBUFS/ETIMEDOUT map generic
  -16. A4 isolated bounded Flame SLPI TX preserves real credit and
  returns actual errors. Actual libssc 0x10c1c increments shared consecutive
  QMI send-error count; >=11 calls trigger_ssr at 0x10c38. Faster genuine
  errors may still trigger genuine SSR. Do not blindly suppress or raise
  this policy; coalesce background attempts, inspect actual reason and
  preserve safety escalation pending real evidence.
* Earlier f25-r10-ssc-recovery5/recovery_policy.h separates physical epoch,
  actual endpoint and independent connection attempts. Stock failed
  qmi_connect leaves reconnecting true without future attempt. A2 actual
  generation/listener recovery, A3 current physical catalog, A4 real
  QRTR credit/transport are complementary.

## Narrow source integration plan

Actual stock private source and exact generated IDL adapter are not yet
available for integration. No binary patch of private layout, PLT, LSDA
or global _service_accessed proposed; this is a genuine transport and
request repair, not sensor disable or fake OK.

1. At actual binder entry start one monotonic absolute foreground deadline
   (existing Recovery::requestWindow 3 s for already-ready connection;
   hard ASH15s unchanged). Every stage must honor remaining budget,
   including lock, construction, CCI send/reply, cancel and drain. On
   reset schedule/coalesce a separate recovery worker; never do the 60x
   lookup/construct/sleep/destruct under sensor mutex/ASH. If not ready,
   return truthful source HIDL INVALID_OPERATION (-38), or through
   existing stock std::exception unwind (-1, less precise but non-OK).
   No asynchronous unrequested activation after a failed foreground call.
2. Worker obtains real stable physical epoch and currently registered
   listener epoch, unique actual SSC endpoint, real SDSP route, previous
   client closed/drained where necessary. A3 verifies real mandatory
   inventory. For exact SUID of an already-enumerated sensor use
   suid_once.c: one new nonblocking QRTR socket and one actual non-default
   SUID subscription (QMI SNS_CLIENT_REQ txn1 on dedicated socket), real
   success ACK+same client ID+exact real expected UID, 250 ms stable
   membership, drain queued revoke and recheck real proof. EAGAIN retry
   only after genuine same-FD/peer RESUME_TX, no arbitrary retransmit.
   No fake UID or handle. Failed/empty proof retains reset. This is not
   a replacement libssc connection or sample stream. A4 bounded lower
   path must be present: R10 sendto can block despite MSG_DONTWAIT.
   Even A4 DATA-only bound still leaves QRTR close() potentially blocking:
   qrtr_release -> qrtr_port_remove -> real DEL_CLIENT broadcast. Never
   call/join in foreground, and no overlapping attempt before actual close
   returns; a user-space elapsed cap cannot cancel a kernel syscall.
   Snapshot callback itself must honor absolute deadline, physically
   read epoch before/after checks and reject current transport generation
   changes. Existing authorized caller domain only, no new permission
   supplied. A source adapter must verify authority and integration.
3. On genuinely ready peer, prepare one live QMI client outside sensor
   mutex, with deadline, actual cancellation/close. request_receipt.h
   provides actual per-request response ownership pattern: use generated
   IDL response type, separate pinned RequestSlot and unique CCI callback
   context rather than shared connection buffer. Verify actual client,
   message, pointer, byte count and transport status before IDL decode.
   Verify actual QMI result/error and SNS result/client ID rules. Callback
   may precede async send return; receipt requires both success. Keep
   storage alive until real callback drainage/CCI release, even after
   logical ticket retired. Do not wait here under sensor-object mutex.
4. For commit, ActivationState binds previously enumerated actual UID,
   current token, per-sensor lifecycle revision and move-only correlated
   receipt. Reset only clears after real membership plus real config
   result; failed or cancelled activation cannot commit later. Replay
   only previously acknowledged/still-requested active config. Client
   cancellation during outage invalidates pending replay; true remote
   stop remains uncertain until ACK or old client proved retired. Never
   report fake successful deactivate. Actual events/wakelocks/flush/direct
   channels retain existing event/transaction semantics. Config ACK is
   not proof actual physical sample arrived.
5. Background retry finite aggregate deadline and per-connection backoff,
   coalescing actual errors. Only genuine physical generation advance
   with old listener stopped/fresh registration can reopen physical
   recovery; same-epoch QMI error cannot synthesize SSR. Existing
   safety escalation retained pending device proof.

This is a real bounded membership helper + request ownership contract;
not yet a production sensors.ssc.so/libssc.so fix. CCI cancellation/lifetime,
generated IDL ABI, subclass rollback, source compilation and device tests
are required. No modification of the existing hard watchdog threshold.

## Source dependencies, pending host tests

Existing reviewed source SHA256 (no vendor binary or private log in source):

    f25-r10-sensor-stability3/inventory_contract.h 63d25d61d3a6cc7b803378f2f54e7a85ad079c7ded6cb3aca3f68c8551a3044a
    f25-r10-sensor-stability3/r7_ssc_wire.h 422f14a09e435566f42b446d62aeb01e50b51672bca1b0e336251c6bf9c32961
    f25-r10-ssc-recovery5/recovery_policy.h b46189c66c33319902ba57430aa6c46a673629e615687e2bb9d0e845f9f20408

From this directory after independent review permits host compilation:

    cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined \
      -I../f25-r10-sensor-stability3 suid_once.c test_suid_once.c \
      -Wl,--wrap=clock_gettime,--wrap=socket,--wrap=getsockname,--wrap=bind,--wrap=sendto,--wrap=poll,--wrap=recvfrom,--wrap=close \
      -o /tmp/flame-suid-once-fixture
    /tmp/flame-suid-once-fixture
    c++ -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined \
      -I../f25-r10-ssc-recovery5 test_receipt.cpp -o /tmp/flame-ssc-receipt-fixture
    /tmp/flame-ssc-receipt-fixture

Scripted QRTR fixture wraps syscalls, never a real device. Cases include
actual parser framing, pre-ACK event, wrong CID/peer/name/txn, missing/
revoked UID, queued revocation exactly at settle, mocked credit vs no
credit, deadline overrun, epoch change and DSP reject. Receipt fixture
uses synthetic 32 B response type (not proprietary layout): early callback,
transport/DSP failure, short/pointer mismatch, cancellation, stale token,
no ACK before real CCI submit, unique ownership and one-time commit.
Neither fixture proves hardware, and nothing deploys this candidate.
