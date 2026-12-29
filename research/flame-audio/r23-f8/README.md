# Flame Audio R23-F8 — Stock OOB Shared-Memory ADM Calibration (`0x10322` / `0x1035d` OOB / `0x10324`)

## Problem Statement (Real-Hardware Proof from R23-F6)
On Pixel 4 (`flame`, SM8150, `slot_b`, PixelOS 17, SELinux `Enforcing`), the paired `R23-F6` run proved on real hardware that the entire normal playback pipeline up through `ADM_CMD_DEVICE_OPEN_V5` and `ADM_CMD_MATRIX_MAP_ROUTINGS_V5` now succeeds:
- `CORE` V3 `MAP` / `REGISTER` / `UNMAP` ACK
- `AFE` protected `RX` / `TX` group + port `START` ACK
- Cirrus per-unit calibration + `VI` / stock health verification
- `ASM` `OPEN` / `FORMAT` / `PP` (`572 B`) ACK
- `ADM` `OPEN_V5` (`R22f` callback fix) + `MATRIX_MAP` ACK

The sole remaining kernel blocker on `R23-F6` was:
- `q6routing stage=apr ret=-110` (`-ETIMEDOUT`) inside `flame_apr_prepare(ticket->afe, 4200)` because ADSP `apr_audio_svc` does not grant a `4200 B` GLINK RX intent for an in-band `4164 B` `ADM_CMD_SET_PP_PARAMS_V6` table.

## R23-F8 Solution (Kernel-Only, PixelOS System Side Untouched)
Built directly on top of the exact verified `R23-F4` kernel baseline (`108/108` tracked SHA-256 + `11` ordered patches, including `R22g` `-EPROBE_DEFER`, `R22h` stereo amp `FLAME_OEM_PCM_GAIN = 17 << 5`, and `R23-F4` clean standby / full-period wait / sleepable worker), `R23-F8` replaces the `4200 B` in-band ADM PP send in `q6routing_flame_stream_open()` with the stock Pixel 4 **out-of-band (OOB) shared-memory ADM protocol** over the already-bound, verified `audio-calibration` DMA supplier (`SMMU SID 0x1b21`, `tag = 1`, `IOVA window 0x10000000..0x1fffefff`):

1. **`flame_core_cal_dma_device_locked()`** (`flame-core-cal-dma.h/.c`):
   - Revalidates live `cal_dma` state (`FL_CORE_DMA_EMPTY`, `local_checked`), matching `core`/`afe`/`binding_epoch`, exclusive IOMMU DMA group/domain, `SMMU SID 0x1b21`, `dma_mask == coherent_dma_mask == 0x1fffffff`, and `bus_dma_limit <= 0x1fffefff` before returning a referenced `struct device *` and `addr_msw = 1`.
2. **`q6adm_callback()` & `q6adm_apr_send_sync_ex()`** (`q6adm.c`):
   - Adds strict handling for `ADM_CMDRSP_SHARED_MEM_MAP_REGIONS` (`0x00010323`, 4-byte nonzero handle, accepting OEM `0x0181`/`0x0081` `36 B` packets and `v0` `24 B` packets while rejecting `0` handle, wrong sizes/ports/tokens, and `BASIC status == 0` spoofing).
   - Preserves all `R22f` `OPEN_V5`, `CLOSE_V5`, `MATRIX_MAP`, and `FM_ADM_SET` invariants.
3. **`q6adm_flame_set_oob()`** (`q6adm.c` + `flame-media.h` + `q6routing.c`):
   - Verifies full `4164 B` `p->adm_data` SHA-256 digest via `fm_check()` before allocating DMA memory.
   - Allocates an `8192 B` (2-page) coherent/uncached buffer on `audio-calibration` (`dma_alloc_coherent`), validates alignment and `[0x10000000, 0x1fffefff]` bounds, copies `4164 B` + zeroes tail, and issues `dma_wmb()`.
   - Executes three small APR packets (`<= 40 B` each — zero dependence on large GLINK RX intents):
     - `ADM_CMD_SHARED_MEM_MAP_REGIONS` (`0x00010322`, `40 B`, `pool=3`, `regions=1`, `prop=0`, `lsw`, `msw=1`, `size=8192`)
     - `ADM_CMD_SET_PP_PARAMS_V6` (`0x0001035d`, `36 B`, `src_port=0x9020`, `dest_port=copp->id`, `lsw`, `msw=1`, `handle`, `size=4164`)
     - `ADM_CMD_SHARED_MEM_UNMAP_REGIONS` (`0x00010324`, `24 B`, `src_port=0`, `dest_port=0`, `handle`)
   - **Fail-closed lifetime**: frees via `memzero_explicit()` + `dma_free_coherent()` + `put_device()` **only** after a verified `UNMAP` ACK (or pre-send `Q6ADM_NOT_SENT` MAP). On any uncertain/timed-out `MAP`, `SET`, or `UNMAP`, the coherent mapping and device reference are permanently quarantined (never unmapped out from under an in-flight DSP read).
   - **Zero secret leaks**: never logs DMA addresses, `mem_map_handle` values, or raw calibration bytes.

## Scope & Compatibility
- **PixelOS system side (`/system`, `/system_ext`, `/product`, Android 17 framework)**: completely untouched.
- **Kernel config / DTB / ramdisk / modules**: unchanged `.config` (`IKCFG`), unchanged `sm8150-google-flame.dtb`, unchanged ramdisk, `420/420` `.ko` CRC match against `vmlinux.symvers`.
- **Hardware claim boundary**: physical speaker output remains unverified until confirmed on the user's Pixel 4.
