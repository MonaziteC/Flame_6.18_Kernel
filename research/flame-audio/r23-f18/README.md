# Flame R23-F18 Cold-Boot Audio RAM Candidate (for installed F15 vendor)

Target: Google Pixel 4 (`flame`, SM8150), PixelOS 17 (`PixelOS_flame-17.0-20261213-2010`, unlocked `slot_b`), SELinux `Enforcing`, ACK `android17-6.18` (`3dd93d5f1d922d5aa97103f2322c46b724c62e17`).
Designed for the already-flashed `vendor_Flame_R23-F15.img` (`a592ec9f...`) with zero `/system`, `/system_ext`, `/product`, Android Framework, or `boot` partition modifications.

## Root Causes Fixed on Top of R23-F17

1. **Missing GLINK `-EBUSY` intent-prepare retry & premature `*sent` in [`afe_apr_send_tracked_locked`](file:///home/antigravity/work/build_r21/f18-src/sound/soc/qcom/qdsp6/q6afe.c)**:
   - Unlike `q6adm.c` and `q6asm.c` (which gained `flame_apr_send_small()` in R23-F9), `q6afe.c` called raw `apr_send_pkt()` once with zero retry, and R23-F17 set `*sent = true` before `apr_send_pkt()`.
   - On Flame GLINK `rpmsg_trysend` (`__qcom_glink_send(..., wait=false)`), `-EBUSY` strictly precedes claiming any remote intent or writing any byte to the TX FIFO.
   - R23-F18 adds a bounded sleepable retry loop (up to 16 retries, `500–1000 us`, checking `afe->service_live` under `reply_lock`, invoking `flame_apr_prepare(afe->apr, 572)` when `pkt_size <= 572`) and only sets `*sent = true` once handoff actually occurs (leaving `*sent` false if GLINK never accepted any bytes on `-EBUSY` or SSR during retry). Short sends, timeouts, and transport errors remain strictly quarantined.
2. **Deadlock in [`flame_owner_revalidate`](file:///home/antigravity/work/build_r21/f18-src/sound/soc/qcom/qdsp6/flame-audio-owner.c) before epoch recovery**:
   - On any subsequent `FLAME_CAL_SET` for Type 16 (`FLAME_AFE_COMMON_RX`) or Type 17 (`FLAME_AFE_COMMON_TX`), `flame-audio-cal-endpoint.c` calls `revalidate_set` before `set_common`.
   - Previously `flame_owner_revalidate()` unconditionally rejected `s->afe.slot[i].attempted == true` with `-EBUSY` without calling `flame_owner_playback_epoch_locked()`, preventing F17's `flame_owner_pre_unmute_recover_locked()` (e.g. RX ACKed + TX unsent) from ever running.
   - R23-F18 acquires `snd_soc_dpcm_mutex_lock(card)` before `mutex_lock(o->lock)` for `FLAME_AFE_COMMON_RX`/`TX` and invokes `flame_owner_playback_epoch_locked()` when `!s->guard.live`, cleanly retiring recoverable generations while keeping genuinely quarantined slots fail-closed (`-EBUSY`).
3. **Stage-1 explicit matched DSP NACK cleanup in [`flame_audio_owner_apply_port_locked`](file:///home/antigravity/work/build_r21/f18-src/sound/soc/qcom/qdsp6/flame-audio-owner.c)**:
   - Clears `s->afe.slot[i].attempted` when nothing entered GLINK TX (`!progress.sent && !progress.acked`) OR when stage 1 (`top_packet`) received a matched terminal DSP rejection (`progress.stage == 1 && !progress.acked && progress.nack`) on a still-quiescent DAI. Any stage-2/postcheck failure, timeout, short send, or malformed response remains strictly quarantined.
4. **Epoch recovery on `FLAME_SP_LOAD` in [`flame_sp_put`](file:///home/antigravity/work/build_r21/f18-src/sound/soc/qcom/qdsp6/flame-audio-owner.c)**:
   - When HAL applies `Cirrus SP Load Config` (`RX`/`TX`) while `!s->guard.live`, acquires `snd_soc_dpcm_mutex_lock(card)` before `mutex_lock(o->lock)` and invokes `flame_owner_playback_epoch_locked()` so recoverable standby/aborted generations advance cleanly before `request_firmware`.

## Preserved Safety & Subsystem Invariants
- SELinux `Enforcing`, dual VI feedback, CS35L36 `temp_warn_thld = 1`, F13 board limits (`0x000 / 0 dB`, `10000 mV`, `3700 mA`), hardware masked readback, no forged ACKs / forced unmute / `persist` writes / AVCS `0x12923`.
- Full F15 integrated feature set: adaptive 60/90 Hz display (`rr.patch` + low-brightness 60 Hz policy intact), USB 3.1 SuperSpeedPlus (`ss-session.patch`, `qmp-dp.patch`, `FLAME_PROFILE=1`, DP disabled), F12 ASM gain/mute/Type 40/`dma_wmb()`, F11 `gpio135`, F10 `sid=0x1b21`, F9 small APR retry, F8 OOB ADM.

## Build Order
Exact F15 -> F16 -> F17 integrated tree (`R22g + F4 + F8 + F9 + F10 + F11 + F14d-audio + ss-session + qmp-dp + f15 + rr + profile.dtsi(FLAME_PROFILE=1) + f16 + f17`) + `f17-to-f18.patch`.
