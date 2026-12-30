# Pixel 4 (flame) Linux 6.18 音频 `DSP returned error[2]` (`ADSP_EBADPARAM`) 完整排查记录（R23-F19b ~ R23-F22）

- **日期**：2026-12-30
- **设备 / 系统**：Google Pixel 4 (`flame`, SM8150)，PixelOS 17 (`PixelOS_flame-17.0-20261213-2010`，解锁 `slot b`)
- **内核基线**：ACK `6.18.39-4k-g3dd93d5f1d92-dirty`
- **仓库分支**：`https://github.com/MonaziteC/Flame_6.18_Kernel` (`develop`，基于 `origin/develop` `bf585dc`)
- **当前已刷入 Vendor**：`vendor_Flame_R23-F15.img`（目标：仅通过内核修复实现“开机即有立体声”，**不重刷 vendor、不改 Android Framework**）
- **硬约束**：保持 SELinux Enforcing、双 `cs35l36` VI 保护（`temp_warn_thld = 1`、硬件寄存器回读、原厂限幅 `0.0 dB` PCM / `10000 mV` boost / `3700 mA` peak）、60/90Hz 无缝刷新率、线性马达 `cs40l25a`、USB 3.1 Gen 2、AOD/LP1。

---

## 1. 核心现象与失败现场（Live 实测证据）

在 `Flame-R23-F22-BootCompleteRproc-RAM.zip`（SHA-256 `fe40a78ef01f000b6dd5a3afd1b8cc1451cc7fe78478cc21a7bf86594d05b296`，内含 `kit/2-ram.img` SHA-256 `cbb1ed8f53e00473a00ea4a5df61f75f5fc793ddf0c8fef61bc00f0510a26bf8`，未填充 DTB `117,767 B` SHA-256 `4754302c5ca655647340736b4de58df9c2a90927a1335877b35c08ba85f03009`）+ `vendor_Flame_R23-F15.img` 真机运行结果：

### 1.1 sysfs 状态节点
- `/sys/module/remoteproc/parameters/flame_defer_status`：
  ```text
  booted n=4 ready=0 adsprpcd=2 persist=0 up=92s ret=0,0,0,0
  ```
- `/sys/module/flame_audio_owner/parameters/first_set_error`：
  ```text
  gen=2 side=0 acdb=513 stage=1 pkt=64 sent=1/1 acked=0 nack=2 ret=-22
  ```
- `normal_init`：`consumed`
- `persist_stage`：`ready`

### 1.2 失败的精确 APR 数据包
失败发生在 **stage=1（RX 拓扑下发）**，首个 64 字节 `struct flame_afe_topology_v3` 包被 ADSP 拒绝：
- `opcode`：`0x000100fa` (`FLAME_AFE_SET_PARAM_V3` / `AFE_PORT_CMD_SET_PARAM_V3`)
- `port_id`：`0x9020` (`TERTIARY_TDM_RX_0`)
- `payload_size`：`24`
- `module_id`：`0x0001020c` (`AFE_MODULE_AUDIO_DEV_INTERFACE` / topology module `0x10027053`)
- `instance_id`：`0`
- `param_id`：`0x0001025a` (`AFE_PARAM_ID_TOPOLOGY_ID`)
- `param_size`：`8`
- `minor_version`：`1`
- `topology_id`：`0x10000ccc`（ACDB ID `513`）
- **ADSP 返回**：`DSP returned error[2]`（`ADSP_EBADPARAM`），内核转为 `-EINVAL` (`-22`)。

### 1.3 内核日志（dmesg）死循环特征
`dmesg` 显示约每 **100 ms** 循环一次 `Flame normal pre-unmute recovery`（已飙升至 `generation=2149..2153`，导致 `logcat -b kernel` 环形缓冲被刷满）：
```text
[ 1056.174647] qcom-q6afe aprsvc:service:4:4: Flame AFE protected TX group CFG ACK
[ 1056.175775] qcom-q6afe aprsvc:service:4:4: Flame AFE protected TX group ON ACK
[ 1056.177141] qcom-q6afe aprsvc:service:4:4: DSP returned error[2]
[ 1056.201554] qcom-q6afe aprsvc:service:4:4: Flame AFE protected TX group OFF ACK
[ 1056.210547] snd-sm8250 sound: Flame normal pre-unmute recovery new generation=2149
...
[ 1056.217906] snd-sm8250 sound: Flame normal AFE RX source verified
[ 1056.219207] snd-sm8250 sound: Flame normal per-unit original Cirrus source accepted
[ 1056.266295] snd-sm8250 sound: Flame normal AFE TX source verified
```
**关键观察**：每一轮都只看到 `TX group CFG ACK` -> `TX group ON ACK` -> `DSP returned error[2]` -> `TX group OFF ACK`，**全程从未出现 `RX group CFG ACK` 或 `RX group ON ACK`**。

### 1.4 用户态日志、进程与文件系统验证
- `ACDB-LOADER` / `audio_hw_primary`：
  - `crus_sp_config_flame_tx.bin` 与 `crus_sp_config_flame_rx.bin` 通过 `ueventd` sysfs fallback 成功加载（`/vendor/firmware/...`）。
  - `Flame Native media real OEM app profile verified: MM5`。
  - `ACDB -> send_hw_delay : acdb_id = 512 path = 1` -> `Error: Sending ACDB AFE result = -1 errno=22` -> `enable_snd_device: spkr_start_processing failed` -> `Flame Native real playback write refused ret=-1`。
- 文件系统完整存在：
  - `/mnt/vendor/persist/audio/audio.cal`（`32 B`，属主 `audioserver:audio`）。
  - `/vendor/etc/acdbdata/OEM/Google-Pixel-4/` 下全部 8 个 ACDB 文件完好。
- 后台服务（`ps -A`）：
  - `tftp_server`（PID `897`, `914`）、`pd-mapper`（PID `901`）、`adsprpcd`（PID `1026`, `1027`）、`android.hardware.audio.service`（PID `5097`）、`audioserver`（PID `5111`）均正常运行。

---

## 2. 已排除的假设与对照审计结论

通过反汇编/字符串比对多个 RAM 内核镜像（`F12`、`F14d`、`F19b`、`F20b`、`F22`）及逐块比对 vendor 镜像差分包，以下 4 类假设已彻底证伪，后续排查**不要重复踩坑**：

1. **已排除：`remoteproc` / ADSP 启动时机过早**
   - 分别测试了延迟 `3s`（F19b/F20b）、`15s`（F21）、`92s`（F22，等待 `boot_completed`）。
   - 结果完全一致：全部在 `stage=1` (`port=0x9020`, `topology=0x10000ccc`) 报 `nack=2` (`-22`)。
   - **结论**：F21/F22 在 `remoteproc_sysfs.c` 中加入的延迟启动逻辑无效，下一步应当回退。

2. **已排除：`adsprpcd` / `fastrpc` / `tftp_server` / `pd-mapper` 缺失**
   - `tftp_server` 与 `pd-mapper` 均已正常拉起。
   - `sscrpcd` / `adsprpcd` 报 `open_device_node failed ... (errno 2, No such file or directory)`（缺少 `/dev/adsprpc-smd`）在 Linux 6.18 主线内核上属于已知正常现象，与此前**有声的 F12** 一致。

3. **已排除：64 字节 APR 报文编码被改坏，或 Vendor F15 音频二进制被改坏**
   - 反汇编 F22 `vmlinux` 中 `flame_afe_topology_encode`（`0xffffffc081251e5c`），其前 64 字节机器码与**能正常出声的 `Flame-R23-F12-RAM.zip` 100% 逐字节一致**。
   - 审计 `f12_build/ack` 中在 F12 之后修改的全部 18 个文件（10 个 DRM/DSI/panel 文件、`cs35l36.c`、`remoteproc_sysfs.c` 及 6 个音频文件），均未改动 `FLAME_AFE_SET_PARAM_V3` 报文结构。
   - 逐个 ext4 数据块审计 `F7->F8`（5 块）、`F9`（3 块）、`F10`（4 块）及 `patch_vendor_f15d.py`：从有声的 F7 到当前 F15，**仅改动了 3 个文本/脚本文件**（`init.flame618.rc` blk `176378`、`flame_audio_persist_check` blk `176585`、`build.prop` blk `2375`），**零 DSP / ACDB / HAL 二进制改动**。

4. **已澄清：`Flame-Live-Audio-Recover.zip` (`FlameVolInit.dex`) 与本次故障无关**
   - 该 dex 仅用于临时修复旧版 vendor 中 `AUDIO_STREAM_ASSISTANT`（stream 11）音量表 `PortVol dB = nan` -> `-inf` 的问题；该问题早在 vendor F7+ 的 `audio_policy_volumes.xml` 中彻底修复，与 ADSP `nack=2` 无关。

---

## 3. 重大发现：`origin/develop` 已有针对性补丁 `3807c9b`

拉取 `origin/develop`（最新 `bf585dc`）后发现，仓库中已经存在专门针对此现象的提交：
- **Commit**：`3807c9b46d5f2b09602d4f3aa4f056e21b13c413`
  - 标题：`flame: reserve the protected RX group before AFE topology SET [skip ci]`
  - 目录：`research/flame-audio/rx-group-before-set/`（包含 `README.md`、`rx-before-set.patch` 及 `test-order.py` / `test-wire.py` / `test-set.py`）
- **根因假设与修复逻辑**：
  - 在 F18/F19+ 的受保护 TDM 流程中，`qcom_flame_vi_afe_prepare_locked()` 先申请了 TX group，随后直接下发 TX 与 RX 两个端口的 `AFE_PORT_CMD_SET_PARAM_V3` 拓扑包，而 **RX TDM group 的配置与开启被推迟到了后续 PCM trigger 阶段**。
  - 这导致首个发往 `port_id=0x9020` (RX) 的 `stage=1` 拓扑包在 **RX group 尚未建立** 时送达 ADSP，与我们在 F22 实测看到的“数百次 `TX group CFG/ON ACK` -> `DSP returned error[2]` -> `TX group OFF ACK`，零 `RX group ON ACK`”完全吻合。
  - `rx-before-set.patch` 的改动：
    1. 修改 `sound/soc/qcom/flame-vi-machine.c`：在 `qcom_flame_vi_afe_prepare_locked()` 校验物理静音后、调用 `flame_audio_owner_apply_port_locked(m->owner, FLAME_AFE_COMMON_RX)` **之前**，先通过 `q6afe_flame_dai_muted_rx_group` 预留并开启静音 RX TDM group；trigger 阶段直接复用 `m->muted_rx_cookie`。
    2. 修改 `sound/soc/qcom/qdsp6/q6afe.c`：在 `flame_send_set_locked()` 中对 RX 端口强制校验 `port->flame_group_claimed` + `FLAME_TDM_GROUP_ACKED` + `port->flame_rx_cookie`。
- **需注意的严谨边界（摘自 `3807c9b` README）**：
  - 旧顺序在早期版本曾成功出声，因此该时序调整是**首要待真机验证的假设**，而非未经验证的定论。
  - 若真机确认出现 `RX group CFG ACK` + `RX group ON ACK` 之后 `stage=1` 仍报 `nack=2`，则立即放弃时序假设，转而对比运行中 DSP 已加载拓扑清单、注册 epoch 与端口 ABI。

---

## 4. 下一步执行计划（Build F23 之前）

1. **回退无效改动**：恢复 `remoteproc_sysfs.c` 中 F21/F22 的 `boot_completed` 延迟启动修改（已证伪）。
2. **合入 `3807c9b` (`rx-before-set.patch`)**：在当前 F18/F19b 内核树上应用 RX group 预留补丁，确保 `RX group CFG/ON ACK` 发生在 `stage=1` RX 拓扑 `SET_PARAM_V3` 之前。
3. **限制 `pre-unmute recovery` 死循环**：对失败重试增加退避/上限，避免每 100 ms 刷屏导致 `logcat -b kernel` 冲掉开机早期关键日志。
4. **严格按二进制不变量构建并打包 RAM 测试包**（基于 `Flame-R23-F19b-GlinkIntent-RAM.zip` 的 `117,767 B` DTB）：
   - 校验 `init_task == 4,736 (0x1280)`、`.BTF == 8,889,502 B`、`.BTF_ids == 4,616 B (2,687 non-zero)`、`420/420` ramdisk `.ko` CRC 一致、同步 `kit/SHA256SUMS` 与根目录 `SHA256SUMS`。
5. **真机验证门槛**：
   - 确认 `dmesg` 出现 `RX group CFG ACK` + `RX group ON ACK` 且 `first_set_error` 无 `nack=2`。
   - 独立验证冷启动直接出声、双 `cs35l36` 硬件保护寄存器读回、暂停/待机后恢复播放、SELinux Enforcing 与 60/90Hz 显示。
