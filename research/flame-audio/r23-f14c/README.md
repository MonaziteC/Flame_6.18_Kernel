# Pixel 4 (`flame`, SM8150) Linux 6.18 — R23-F14c Kernel & R23-F10 Vendor Record

- **Date**: 2026-12-30
- **Branch**: `develop` (all commits tagged `[skip ci]`)
- **Base OS**: PixelOS 17 (`PixelOS_flame-17.0-20261213-2010`, slot `b`, SELinux Enforcing)
- **Constraints Preserved**: Kernel & vendor only (no Framework edits), SELinux Enforcing, dual CS35L36 VI protection + `temp_warn_thld = 1` + hardware register readback checks.

## 1. Kernel Changes (`R23-F13` -> `R23-F14` -> `R23-F14c`, Verified Booting)

1. **CS35L36 Stock Amp Limits (`sound/soc/codecs/cs35l36.c` + DTB)**:
   - Restored Pixel 4 stock limits (`CS35L36_SAFE_PCM_REG = 0x000` / 0.0 dB, `CS35L36_SAFE_BST_VCTL` = 10000 mV / `0x96`, `CS35L36_SAFE_BST_IPK` = 3700 mA / `0x2a`) and updated `speaker-amp@40` / `speaker-amp@41` in DTB (`cirrus,boost-ctl-millivolt = <10000>`, `cirrus,boost-peak-milliamp = <3700>`).
   - Retained dual VI protection, `temp_warn_thld = 1`, and `cs35l36_flame_expect_locked()` readback enforcement.
2. **USB 3.1 Gen 2 (`usb_1_qmpphy`) & DisplayPort Deadlock Fix (DTB)**:
   - Enabled `usb_1_qmpphy` (`status = "okay"`). Live device verified: `/sys/class/udc/*/maximum_speed = super-speed-plus` (10 Gbps).
   - Kept `displayport-controller@ae90000` (`mdss_dp`) `status = "disabled"`: `qcom,pmic-typec c440000.spmi:pmic@2:typec@1500` fails probe with `-22`, which causes `mdss_dp` -> `usb_1_qmpphy` (`drm_aux_bridge`) -> `typec@1500/connector` to `-EPROBE_DEFER` indefinitely and block `msm_dpu` / `ae94000.dsi`.
3. **Seamless 60/90Hz Refresh-Rate Switch Path**:
   - Added in-place DCS refresh switch (`nt37280_apply_refresh_dcs`, `msm_dsi_host_flame_set_vrefresh`, `drm_bridge_connector_flame_lp_commit`) across `dsi_host.c`, `drm_bridge_connector.c`, `msm_atomic.c`, and `panel-lg-nt37280-lh568wf3-ed01.c`.
4. **F14 Boot-Hang Root Cause & ABI Fix (`F14` -> `F14c`)**:
   - Root cause: building without `pahole` caused Kbuild to silently drop `CONFIG_DEBUG_INFO_BTF`, `CONFIG_SCHED_CLASS_EXT`, and `CONFIG_EXT_GROUP_SCHED`, shrinking `struct task_struct` by 192 bytes (`THREAD_CPU_CONTEXT` 3536 -> 3344) across 29 recompiled `.o` files while `kernel/sched/core.o` stayed at `0x1280` (4736 B) and `.BTF_ids` stayed zeroed.
   - Fix: restored F12 `.config` with `pahole v1.30`, regenerated `asm-offsets.h` (`THREAD_CPU_CONTEXT = 3536`), recompiled all 29 `.o` files (`init_task` == 4736 B), ran full `vmlinux.o` -> `kallsyms` -> `resolve_btfids` -> `sorttable` -> `vmlinux` -> `Image` -> `Image.gz`, and synced both `kit/SHA256SUMS` and root `SHA256SUMS`.

## 2. Vendor Changes (`R23-F8` -> `R23-F9` -> `R23-F10`)

1. **60/90Hz Mode Filter Fix (`/vendor/build.prop`)**:
   - Root cause: `/vendor/build.prop` hardcoded `ro.vendor.hwc.drm.min_refresh_rate=85`, causing `android.hardware.composer.hwc3-service.drm` to drop the 60Hz DRM mode (`Skipping display mode ... (Refresh not above min)`) and expose only `hwcId=2` (90.00 Hz) to SurfaceFlinger.
   - Fix: changed `ro.vendor.hwc.drm.min_refresh_rate=85` -> `55` (preserving exact inode mode `0644` and SELinux xattr `u:object_r:vendor_file:s0`).
2. **Cold-Boot Audio & Early Persist Bind-Mount (`/vendor/etc/init/init.flame618.rc`)**:
   - Root cause (F8): built-in 6.18 kernel never sets `vendor.all.modules.ready=1`, so F8's `remoteproc` trigger never fired.
   - Root cause (F9): starting `remoteproc3` (ADSP) in `post-fs-data` brought `card0` up before `/mnt/vendor/persist/audio` (`audio.cal`) was mounted by `init.flame-audio-persist.rc` at `sys.boot_completed=1`; `vendor.audio-hal` opened `card0` without `audio.cal`, and `flame-audio-cycle` set `persist_stage=ready` without restarting `audioserver`, leaving CS35L36 gated/muted.
   - Fix (F10): mount `/mnt/vendor/flame-persist-ro` (`ro nosuid nodev noexec noatime noload`) and bind-mount `/mnt/vendor/persist/audio` in `on post-fs` (before `on late-fs` / `vendor.audio-hal` starts), then start `remoteproc2 -> 1 -> 0 -> 3 (recovery disabled)` with idempotent fallbacks in `on post-fs-data`, `on boot`, and `on property:sys.boot_completed=1` (`u:object_r:vendor_configs_file:s0`, `e2fsck -fn` 0 errors).

## 3. Verified Artifact SHA-256 Ledger

| Artifact | Size (bytes) | SHA-256 |
| --- | ---: | --- |
| `Flame-R23-F14c-Fixed-RAM.zip` | 24,534,072 | `06474fd1d95a75270a53ff397de02ddb1808a80df2de28604fea995c1af53847` |
| `kit/2-ram.img` (F14c) | 24,256,512 | `ea833b071489f41d98b7044ce3505ee5c493df768ac4aa35c4f98bf7e41f010d` |
| `vendor_Flame_R23-F7.img` | 941,215,744 | `2851d1cf1b3cb99afa60f2edc7721486b9d369a1f764f89ca8640196ca604d06` |
| `vendor_Flame_R23-F8.img` | 941,215,744 | `98097bd06858bbc932d97e6ba91897bdd8cb3740c58100be976b35faa3a82246` |
| `vendor_Flame_R23-F9.img` | 941,215,744 | `758089001cbe9af9d799323c4d8e3e16246a4ae3c9d8e60d67ba1730e56d698d` |
| `vendor_Flame_R23-F10.img` | 941,215,744 | `ece2d2ac95a6d48f1e2d7bdf2832f9608f7c8ff4d684303118f5fd323943190b` |
| `Flame-Vendor-F10-Audio-60-90Hz-Delta.zip` | 10,390 | `c0bd5b2c86599908c069f34d9ec35991537537972d34e54a427ae33050f2395d` |
