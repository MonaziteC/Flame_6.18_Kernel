# Pixel 4 (`flame`) Linux 6.18 Audio — R23-F23 Audit, Fixes & One-Shot Diagnostics

- **Target**: Google Pixel 4 (`flame`, SM8150), PixelOS 17 (`PixelOS_flame-17.0-20261213-2010`, unlocked `slot b`), `vendor_Flame_R23-F15.img` (no vendor reflash, zero Android Framework modifications).
- **Kernel**: `6.18.39-4k-g3dd93d5f1d92-dirty` (`BTF` 8,889,502 B, `BTF_ids` 4,616 B, `init_task` 4,736 B / `0x1280`, `sched_ext` + `EXT_GROUP_SCHED` intact, `18,870/18,870` exported symbol CRCs identical to F22/ramdisk).
- **RAM Boot Package**: `Flame-R23-F23-RxGroupDiag-RAM.zip` (repacked strictly on top of `Flame-R23-F19b-GlinkIntent-RAM.zip`, `117,767`-byte DTB `4754302c5ca6...`, boot v2 SHA1 `be5c4bcd02d1fea996e8b9018484de9e4725e836`, SHA256 `be7e38387d9640255ecc86f3e7bd71dade9bc76accaab597475e081f4e5a1314`).

## 1. Five-Point Static & Historical Audit (Facts vs. Inferences vs. Open Hypotheses)

### (1) F12 (Working Audio) vs. F22 (NACK=2)
- **Verified Fact**: F12 achieved working stereo audio on `flame` using the same 64-byte `AFE_PORT_CMD_SET_PARAM_V3` (`0x000100fa`) topology packet and without reserving the RX TDM group before RX topology SET.
- **Verified Fact**: F22 failed at RX topology SET (`port_id=0x9020`, `acdb_id=513`, `topology_id=0x10000ccc`) with explicit DSP status `ADSP_EBADPARAM` (`2`), while TX group CFG/ON ACKed.
- **Conclusion (Fact vs. Hypothesis)**: Because F12 previously succeeded under the old init order, RX-group-before-SET cannot be assumed to be the sole root cause. It is a **candidate fix** (audited & integrated from `3807c9b`) paired with one-shot first-root-cause diagnostics so a single boot either restores audio or proves the exact remaining cause.

### (2) `gen=1 -> gen=2` Transition
- **Verified Fact**: In F22, `first_set_error` latched on `gen=2` (`generation=2`), leaving `gen=1` unobserved once `dmesg` wrapped during the 100 ms retry storm.
- **F23 Instrumentation**: `audio_diag` records `gen1` and `gen2` timestamps, `tx_on`/`rx_on`/`set_rx`/`set_tx` progress bits, and exact `exit_reason(ret)` without overwriting the first failure.

### (3) Topology `0x10000ccc` & CORE V3 Global Registration
- **Verified Fact**: `q6core_flame_v3_register()` uses mapped DMA (`SHMEM8_4K` pool=3, 1 region, 4096 B) via `MAP` (40 B) -> `REGISTER` (36 B, opcode `0x00012923`, 4060-byte hash-pinned `0x132ac` V3 property with 65 records including `0x10000ccc` RX and `0x10001ccc` TX containing module `0x10027053` instance 0) -> `UNMAP` (24 B). It does **not** use the legacy in-band AVCS `0x12923` hard-reset path.
- **F23 Instrumentation**: `audio_diag` records CORE V3 `MAP`/`REGISTER`/`UNMAP` return codes and DSP statuses directly.

### (4) Coral 4.14 Field-by-Field APR Wire Audit
- **Verified Fact**: `flame_afe_topology_v3` matches stock Coral 4.14 `afe_send_port_topology_id` + `q6afe_set_params_v3` byte-for-byte (64 bytes total):
  - `apr_hdr` (20 B): `hdr_field=0x50`, `pkt_size=64`, `src_domain=4`, `src_svc=4`, `dest_domain=4`, `dest_svc=4`, `src_port=0`, `dest_port=0`, `token=0x80000000|seq`, `opcode=0x000100fa`.
  - Body (44 B): `port_id=0x9020`, `reserved=0`, `addr_lsw/msw/handle=0` (in-band), `payload_size=24`, `module_id=0x0001020c`, `instance_id=0`, `param_reserved=0`, `param_id=0x0001025a`, `param_size=8`, `minor_version=1`, `topology_id=0x10000ccc`.
- **F23 Instrumentation**: `audio_diag` captures the exact 64-byte raw transmitted packet and matched APR response on the first failing topology SET.

### (5) `phase=length op=203 bytes=56 compat=1 ret=-22` & `ACDB send_hw_delay errno=22`
- **Verified Fact**: `op=203` (`FLAME_CAL_SET`, 32-bit `compat=1` `libacdbloader.so`) passes a 56-byte buffer (`32B base + 16B hdr + 1*8B entry`), whereas `flame-audio-cal-endpoint.c` accepts `32/36/40/44/48/52` and `248` (`32 + 16 + 25*8`). `ACDB send_hw_delay` (`acdb_id=512, path=1`) is optional IMS A/V sync; `ACDB-LOADER` continues past it.
- **F23 Policy**: Strictly preserves `-EINVAL` rejection (no ABI widening) and adds read-only `ioctl56` observation (`count`, `type`, `entries`) in `audio_diag`.

## 2. R23-F23 Implemented Changes (`f22-to-f23.patch`)

1. **Reverted F21/F22 `remoteproc_sysfs.c` Deferred Boot Hack**: Restored `drivers/remoteproc/remoteproc_sysfs.c` byte-for-byte identical to `remoteproc_sysfs.c.orig`. Zero fixed waits, zero 120 s floor, `flame_defer_status` removed.
2. **Audited & Integrated `3807c9b` RX-Group-Before-SET + Cookie Hardening**:
   - Reserves muted RX TDM group (`CFG ACK` -> `ON ACK`) after TX group `ON ACK` and CS35L36 physical mute/off readback, strictly before RX topology `SET_PARAM_V3`.
   - Hardened `prepare_unlock` error teardown in `sound/soc/qcom/flame-vi-machine.c`: `if (ret && (m->epoch_bound || m->muted_rx_cookie))` guarantees muted RX group revocation even when failure occurs before `epoch_bound` is set.
   - Zero protection bypass, zero forged ACKs, zero forced unmute; CS35L36 VI protection, readback, `temp_warn_thld=1`, and stock limits (`0x000` 0.0 dB / 10000 mV / 3700 mA) preserved.
3. **Fixed `ADSP_EBADPARAM` 100 ms Infinite Retry Storm**:
   - Added `perm_reject_*` latch in `sound/soc/qcom/qdsp6/flame-audio-owner.c` distinguishing permanent DSP parameter rejections (`ADSP_EBADPARAM=2`, `ADSP_EUNSUPPORTED=3`) from retryable errors (`-EBUSY` unsent, `ADSP_EBUSY=8`, `ADSP_ENOTREADY=9`) and unknown transport states (timeout/short-send/malformed).
   - Suppresses identical retries on the same `(binding_epoch, session, port, acdb_id, topology)` while automatically allowing re-init on SSR (`binding_epoch` change), new session, or changed `(acdb_id, topology)` (e.g., SAFE `514`).
4. **Embedded Bounded Read-Only One-Shot Diagnostics (`/sys/module/flame_audio_owner/parameters/audio_diag`, mode `0400`)**:
   - New header `sound/soc/qcom/qdsp6/flame-audio-diag.h` + hooks in `flame-audio-owner.c`, `q6afe.c`, `q6core.c`, `flame-vi-machine.c`, and `flame-audio-cal-endpoint.c`.
   - Immune to `dmesg` ring wrap; preserves first root cause permanently.

## 3. Verification Results

- **Host Unit Tests**:
  - `research/flame-audio/rx-group-before-set/test-wire.py`: **PASS**
  - `research/flame-audio/rx-group-before-set/test-order.py`: **PASS**
  - `research/flame-audio/r23-f23/test-f23.py` (`clang-19 -Wall -Wextra -Werror -fsanitize=undefined`): **PASS (6/6 C tests + 4/4 source invariants)**
- **Kernel Binary Verification**:
  - `init_task`: `4,736` bytes (`0x1280`) — **PASS**
  - `.BTF`: magic `0xeb9f`, `8,889,502` bytes; `.BTF_ids`: `4,616` bytes (`2,687` non-zero) — **PASS**
  - Symbol CRCs: `18,870/18,870` match baseline F22 / ramdisk `.ko` (`0` missing, `0` mismatched) — **PASS**
  - Required symbols (`audio_diag`, `first_set_error`, `normal_init`, `flame_diag_*`, `scx_bpf_dsq_insert`) present; F21/F22 `flame_defer_*` symbols absent — **PASS**
  - RAM zip: boot v2 header, DTB `117,767` bytes (`4754302c5ca6...`), `kit/SHA256SUMS`, and root `SHA256SUMS` — **PASS**
