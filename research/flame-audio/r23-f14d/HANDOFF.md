# Pixel 4 (`flame`, SM8150) Linux 6.18 音频与显示审查交接文档（R23-F14d / Vendor R23-F10）

- **日期**：2026-12-30
- **仓库与分支**：`https://github.com/MonaziteC/Flame_6.18_Kernel`（`develop` 分支，所有 commit 需带 `[skip ci]`）
- **目标环境**：Google Pixel 4 (`flame`, SM8150)，PixelOS 17（`PixelOS_flame-17.0-20261213-2010`，slot `b`），ACK `6.18.39-4k-g3dd93d5f1d92-dirty`
- **硬性约束**：
  1. 仅允许修改 **kernel** 与 **vendor**，禁止修改 Android Framework。
  2. 必须保持 **SELinux Enforcing**。
  3. 必须保留双 **CS35L36** 功放的 VI 保护、`temp_warn_thld = 1` 与硬件寄存器 readback 校验（当前使用 Pixel 4 原厂上限：`0x000` / 0.0 dB PCM、`10000 mV` boost、`3700 mA` peak）。
  4. 所有 RAM 启动包必须同时更新并校验 `kit/SHA256SUMS` 与根目录 `SHA256SUMS`。

---

## 一、重点回顾：之前音频到底是怎么“临时打通”发声的

在引入 F9/F10 vendor 与 F14 系列内核改动之前，实机在 **R23-F12 内核 + R23-F7/F8 vendor** 上已经成功出过声音。当时打通音频依赖的是以下 **4 个条件同时满足**：

### 1. R23-F12 内核三项核心修复（见 `research/flame-audio/r23-f12/f11-to-f12.patch`）
1. **ASM `VOL_CTRL` 单位增益与取消静音（`sound/soc/qcom/qdsp6/q6asm.c`）**：
   - POPP 拓扑 `0x1000ffff`（`AUDPROC_OFFLOAD_EFFECTS`）包含 `ASM_MODULE_ID_VOL_CTRL`（`0x00010bfe`）。
   - 原厂 `Global_cal.acdb` 只配置了 `0x00010c29`（soft vol stepping），没有设置 `MASTER_GAIN`（`0x00010bff`）和 `MUTE_CONFIG`（`0x00010c01`）。
   - F12 在 `q6asm_flame_set()` 成功后立刻通过 `FM_ASM_SET`（`0x0001320d`，76 字节 V3 格式）下发 `MASTER_GAIN = 0x2000`（0 dB 单位增益）和 `MUTE_CONFIG = 0`（取消静音）。
2. **`ADM_RTAC_AUDVOL`（Type 40）校准类型支持（`flame-audio-owner.c`、`flame-audio-cal-uapi.c`、`flame-audio-cal-endpoint.c`、`flame-media-cal-metadata.h`）**：
   - 运行期 `libvolumelistener.so` 调音量时会下发 `type=40`，之前 F11 连续返回 13 次 `-95`（`-EOPNOTSUPP`）。
   - F12 增加了 8192 字节 slot（`media_buf[5]`），在同 epoch 已有 `(acdb, app)` 空表证明时放行空 `extent == 0` 更新。
3. **PCM DMA 写屏障（`sound/soc/qcom/qdsp6/q6asm-dai.c`）**：
   - 在 `q6asm_dai_copy()` 的 `copy_from_iter()` 之后插入 `dma_wmb()`，确保 Normal-NC 播放缓冲（SMMU SID `0x1b21`）在通知 DSP 之前全局可见。

### 2. R23-F7 Vendor 音量曲线修复（`/vendor/etc/audio_policy_volumes.xml`）
- R23-F12 实机首测时，内核侧 ASM/ADM/AFE/CS35L36 全链路 ACK 通过，但 `AudioFlinger` 的所有音轨 `PortVol dB = nan`、`G db = -inf`、`Signal power history: (none)`，内核也连续报 `first 50 copies all-zero`。
- 根因：Pixel 4 原厂 Android 13 衍生的 `/vendor/etc/audio_policy_volumes.xml` 缺少 `AUDIO_STREAM_ASSISTANT`（stream 11），导致 PixelOS 17 的 `AS.AudioService` 反复报错 `Failed to init min/max for volume group -1 for stream 11`，从而阻塞了**所有**音频流的 `Index Min/Max` 初始化。
- 在 `vendor_Flame_R23-F7.img` 中补入 `research/flame-audio/r23-f12/vendor-audio_policy_volumes-assistant.xml` 后，各音量组初始化恢复正常，`PortVol dB` 从 `nan` 恢复为正常分贝值，用户空间开始输出非零 PCM。

### 3. 关键时序：为什么之前“临时”能发声，而改成冷启动就失败了
这是整个音频链路最关键的历史背景：
1. **R23-F4/F5 设计的 `persist` 校验状态机（`init.flame-audio-persist.rc` + `/vendor/bin/flame_audio_persist_check`）**：
   - 原设计在 `on property:sys.boot_completed=1` 触发 `vendor.flame-audio-pre`，按 `mount` -> `source` -> `bind` -> `bound` 顺序把 `/dev/block/platform/soc/1d84000.ufshc/by-name/persist` 只读挂到 `/mnt/vendor/flame-persist-ro`，再 bind-mount `/mnt/vendor/persist/audio`（提供 `audio.cal`），全部验证通过后才把属性 `vendor.flame.audio.persist_stage` 设为 `ready`。
   - `audio.primary.msmnile.so` 中的 `flame_boot_claim_live_primary()`（见 `research/flame-audio/r23-f5/source/r23-f5-hal-boot-recovery.patch`）会检查 `vendor.flame.audio.persist_stage`（若为 `blocked` 或未就绪会拒绝推进）。
2. **`remoteproc` 启动顺序**：
   - 必须按 `remoteproc2 -> remoteproc1 -> remoteproc0 -> remoteproc3 (recovery=disabled)` 启动，ADSP（`remoteproc3`）起来后 `card0` 才注册。
   - F8 中曾试图用 `on property:vendor.all.modules.ready=1` 触发，但 6.18 内核驱动为 built-in，从不设置该属性，导致 F8 不会自动拉起 `remoteproc`。
3. **内核里的 120 秒硬门槛（`flame-audio-owner.c` 第 76 行与第 2543 行）**：
   ```c
   if (ktime_get_boottime_seconds() < 120)
       return -EAGAIN;
   ```
   - 之前临时打通时，是在开机进入系统、等待时间超过 **120 秒** 后，由晚阶段 `remoteproc` + `persist` 挂载完成，再触发 `vendor.audio-hal` / `audioserver` 周期（`flame_native_claim()` 通过 120 秒检查 -> `FLAME_NORMAL_ARMED` -> `type39 ret=0` -> `CORE V3 Ready ret=0`），从而成功出声。
   - F12 首次出声时功放处于保守安全限幅（`-26.0 dB / 4500 mV / 1600 mA`），F13 恢复为原厂上限（`0.0 dB / 10000 mV / 3700 mA`）后实机音量恢复正常。

---

## 二、F13 -> F14c -> F14d 与 Vendor F9/F10 引入的回归与问题清单（请重点审查）

本节如实列出近期改动中出现的所有 bug 与尚未实机验证的风险点，供外部代码审查直接切入。

### 问题 1（高优先级）：F14c + F10 冷启动音频无声（`writeErrors=9413`）
- **实机现象（F14c + F10）**：
  - `dumpsys media.audio_flinger` 显示：`Standby: yes`、`Signal power history: (none)`、`numTracks=1 writeErrors=9413 underruns=4 overruns=9162`。
- **已确认根因 #1（已在 F14d 中修改，尚未实机测试）**：
  - F10 在 `init.flame618.rc` 的 `on post-fs` 阶段提前挂载了 `persist/audio` 并拉起了 `remoteproc2->1->0->3`，导致 `vendor.audio-hal` 在开机 ~10 秒内就调用 `flame_native_claim()`，直接撞上 `flame-audio-owner.c` 的 `ktime_get_boottime_seconds() < 120` 返回 `-EAGAIN`。
  - F14d 已删除 `flame-audio-owner.c` 第 76 行和第 2543 行的两处 120 秒判断（完整 diff 见同目录 `r23-f14d-audio.patch`）。
- **高度疑似的根因 #2（尚未修复，请 ChatGPT 重点审计！）**：
  - F10 在 `init.flame618.rc` 的 `on post-fs` 中直接 `mkdir`/`mount` 了 `/mnt/vendor/flame-persist-ro` 和 `/mnt/vendor/persist/audio`，但 vendor 镜像中**同时保留了原有的 `init.flame-audio-persist.rc` 和 `/vendor/bin/flame_audio_persist_check`**。
  - `audio.primary.msmnile.so` 的 `flame_boot_claim_live_primary()` 依赖 `vendor.flame.audio.persist_stage` 属性：
    1. 在 `on post-fs` 到 `sys.boot_completed=1` 期间，`vendor.flame.audio.persist_stage` 尚未被 `flame_audio_persist_check` 设为 `ready`；
    2. 到 `sys.boot_completed=1` 时，`vendor.flame-audio-pre` 运行 `flame_audio_persist_check pre`，如果它发现 `/mnt/vendor/flame-persist-ro` 或 `/mnt/vendor/persist/audio` 已经被预先挂载，是否会进入 `verify` -> `ready`，还是直接报错置为 `blocked`？
    3. 即使最终置为 `ready`，之前已经在 `late-fs` 阶段启动并失败的 `vendor.audio-hal` 不会自动重新执行初始校准，需要核查 `flame_audio_persist_check` 源码（`research/flame-audio/r23-f4/source/flame_audio_persist_check.c` 与 `r23-f5/source/f5-boot-review.patch`）以及 `audio.primary.msmnile.so` 的重试逻辑。

### 问题 2（高优先级）：刷新率从“锁 90Hz”变成了“固定 60Hz”
- **历史经过**：
  - F8/F9 时 `/vendor/build.prop` 中存在 `ro.vendor.hwc.drm.min_refresh_rate=85`，导致 `android.hardware.composer.hwc3-service.drm` 启动时丢弃 60Hz 模式（只暴露 90Hz）。
  - F10 将 `/vendor/build.prop` 改为 `ro.vendor.hwc.drm.min_refresh_rate=55` 后，用户实机反馈**刷新率反而固定在了 60Hz**。
- **请 ChatGPT 重点审查的内核代码（见同目录 `r23-f14d-drm-and-codec-changes.txt`）**：
  - `drivers/gpu/drm/display/drm_bridge_connector.c`（`drm_bridge_connector_flame_try_seamless_rr` 与 `drm_bridge_connector_flame_lp_commit`）
  - `drivers/gpu/drm/msm/msm_atomic.c`（第 212–215 行、第 322–342 行）
  - `drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c`、`dpu_encoder_phys_cmd.c`、`dpu_encoder.h`、`dpu_encoder_phys.h`
  - `drivers/gpu/drm/msm/dsi/dsi_host.c`（`msm_dsi_host_flame_set_vrefresh`）
  - `drivers/gpu/drm/panel/panel-lg-nt37280-lh568wf3-ed01.c`（`nt37280_apply_refresh_dcs` 与 `nt37280_lp_apply`）
- **重点怀疑方向**：
  1. `drm_bridge_connector_flame_try_seamless_rr()` 清除了 `mode_changed` / `needs_modeset` 后，HWC3 / DRM atomic commit 是否真正触发了 `drm_bridge_connector_flame_lp_commit()` 中的 90Hz DCS 切换？
  2. `panel-lg-nt37280-lh568wf3-ed01.c` 默认首个模式是否为 60Hz，在 `min_refresh_rate=55` 放开 60Hz 后，SurfaceFlinger / HWC3 是否把 60Hz 当成了默认/唯一有效配置，或者切 90Hz 时 `drm_atomic_check` / `nt37280_lp_apply` 返回了错误（例如 `ctx->lp.phase != FLAME_NT37280_NORMAL` 或 `flame_seamless_hz` 未被设置）？
  3. 同步更新 TE / DPU 时钟与 `drm_calc_timestamping_constants()` 的时机是否与 `vblank` 冲突？

### 问题 3（已在 F14d 修复，待实机确认）：系统设置中 Kernel 版本显示 `Unavailable`
- **根因**：F14c 绕过 `gendwarfksyms` 手动链接 `vmlinux` 时，未链入 `init/version-timestamp.o`，导致 `/proc/version` 尾部变为 `# SMP PREEMPT `（缺少 `#<数字>` 构建号和构建日期）。Android Settings 的 `DeviceInfoUtils.formatKernelVersion()` 正则强制匹配 `#\d+`，匹配失败后界面显示 `Unavailable`。
- **F14d 修复**：在 `link-vmlinux.sh` 中保留并链入 `init/version-timestamp.o`，已通过 `strings arch/arm64/boot/Image` 验证包含完整 banner：
  `Linux version 6.18.39-4k-g3dd93d5f1d92-dirty (spark@ace) (Debian clang version 19.1.7 (3~deb12u1), Debian LLD 19.1.7) #4 SMP PREEMPT Tue Dec 29 20:46:40 UTC 2026`。

### 问题 4（已在 F14c/F14d 修复，历史教训记录）：F14 卡启动
- **根因**：构建环境缺少 `pahole` 时，Kbuild 静默关闭了 `CONFIG_DEBUG_INFO_BTF`、`CONFIG_SCHED_CLASS_EXT`、`CONFIG_EXT_GROUP_SCHED`，导致 `struct task_struct` 缩小 192 字节（`THREAD_CPU_CONTEXT` 3536 -> 3344），29 个重编 `.o` 与未重编的 `kernel/sched/core.o`（`init_task = 0x1280`）ABI 错位。
- **F14c/F14d 已验证**：`init_task` 大小严格为 `0x1280`（4736 B），`.BTF`（`8,889,502` B）与 `.BTF_ids`（`4616` B，非零字节 `2687`）均已通过 `resolve_btfids` 正确写入。

---

## 三、本目录（`research/flame-audio/r23-f14d/`）文件索引

| 文件 | 说明 |
| --- | --- |
| `HANDOFF.md` | 本交接与问题审查文档 |
| `r23-f14d-audio.patch` | 相对 F11 基线的完整音频内核 diff（6 个 `sound/soc/qcom/qdsp6/` 文件，含 F12 全部音频修复 + F14d 移除 120 秒门槛） |
| `r23-f14d-drm-and-codec-changes.txt` | F13/F14c/F14d 改动的所有非音频内核源码片段（`cs35l36.c` 原厂限幅 + 9 个 DRM/DPU/DSI/Panel 60/90Hz 无缝切换文件） |
| `init.flame618.rc` | R23-F10 vendor 当前使用的 `/vendor/etc/init/init.flame618.rc` |
| `BUILD-EVIDENCE.json` | F14d 内核包与 F10 vendor 镜像的字节大小、SHA-256 及 ABI 校验记录 |

---

## 四、已构建产物 SHA-256 台账

| 产物 | 大小 (bytes) | SHA-256 | 状态 |
| --- | ---: | --- | --- |
| `Flame-R23-F14d-ColdAudio-RAM.zip` | 24,535,534 | `65b94741db62d2140e8b4668ea49bf96bb5f252ba1981e7182d78e9f7fd856c0` | 已校验 SHA256SUMS，待实机测试 |
| `kit/2-ram.img` (F14d) | 24,260,608 | `1ed4e722790a3594ac2a30e83bce185ed3c83dc7374059f4b076881c03ad57b0` | `init_task=0x1280`, `.BTF_ids` 非零, `version-timestamp.o` 已链入 |
| `Flame-R23-F14c-Fixed-RAM.zip` | 24,534,072 | `06474fd1d95a75270a53ff397de02ddb1808a80df2de28604fea995c1af53847` | 已实机进桌面；音频无声、版本 Unavailable、锁 60Hz |
| `vendor_Flame_R23-F10.img` | 941,215,744 | `ece2d2ac95a6d48f1e2d7bdf2832f9608f7c8ff4d684303118f5fd323943190b` | `min_refresh_rate=55` + `post-fs` 挂载/remoteproc，`e2fsck -fn` 0 错 |
| `Flame-Vendor-F10-Audio-60-90Hz-Delta.zip` | 10,390 | `c0bd5b2c86599908c069f34d9ec35991537537972d34e54a427ae33050f2395d` | F8/F9 -> F10 增量补丁包 |
