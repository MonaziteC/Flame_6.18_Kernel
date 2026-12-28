# Flame V29 R15：原厂校准只读准备、正常音频服务一次性启动及验收

以下命令使用 Windows PowerShell，在解包目录（`adb.exe` 在当前目录或 PATH 中）运行。必须是**本次 R15 RAM 包**，Pixel 4 (`FLAME618`) 正常进桌面、完成启动、SELinux `Enforcing`，四个原有 remoteproc 均正常。必须先使用本包的 Health/Audio 精确 vendor delta 生成并按既有工程流程安装新 vendor 副本；本音频脚本不会再刷 vendor、切换 slot、调用 R14/R13 工厂诊断控制或强制解除静音。

## 1. 原厂只读音频校准准备

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Prepare-PersistReadOnly-R15.ps1 -Serial FLAME618 -Root -PrepareReadonlyPersist
```

这是已授权的**只读原厂音频子目录**准备，不是覆盖整个 `/mnt/vendor/persist`。脚本会：

- 核实实际原厂 `PARTNAME=persist` GPT 子分区和物理 `ro=1`，原有安全目录 `/mnt/vendor/persist/data`、`secnvm` 保留在已验证的 `/mnt` RAM tmpfs，原 inode 不变；其余目录不动。
- 只在 shell、Android init、实际正常音频 HAL 共享同一真实 mount namespace，而且原 `/mnt/vendor/persist/audio` 已存在、真实空目录时，使用普通 Android 已有权限把 original ext4 分区挂到独立 `/mnt/vendor/flame-persist-ro`（`ro,noload,nosuid,nodev,noexec,noatime`），再仅把真正原厂 `/audio` bind 到已验证空的原目录。
- 验证独立原厂 mount 的 root `/` 与真实 audio bind 的 root `/audio`、相同真实原 GPT major:minor、VFS 和 superblock 的 RO、ext4 `noload`/`norecovery`，三个 namespace 均一致，源/目标为同一真实 24-byte 原厂常规文件（单硬链、同 inode 和原标签）。
- 不读取、打印、复制或上传 calibration bytes，不创建或覆盖 `audio.cal` 或任何原有文件。如果任一条件不成立、非空、SELinux/DAC 拒绝挂载，立即 STOP；不 remount 绕过、不另尝试文件 bind。不删除任何已有内容，也不自动清理/重试一半完成的只读挂载。

只有 `PERSIST_READONLY_SOURCE_METADATA_OK=1` 才是当前同机原厂校准**元数据**准备通过（不是 audio.cal 内容、DSP、保护反馈或声音成功）。默认不带 `-PrepareReadonlyPersist` 是完全只读元数据检查。

## 2. 一次性正常原厂 HAL 后置启动和普通播放验收

先确保稳定桌面、ADB可用、手机正常音频播放器暂停。第1步成功后执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-AudioNormal-R15.ps1 -Serial FLAME618 -Root -StartNormalHal -ObservePlayback -ObserveSeconds 60
```

`-StartNormalHal` 仅在此明确命令中启用；默认只观察。脚本先验证同一 R15 boot ID、Enforcing、boot completed、uptime至少120秒、四个 remoteproc、实际正常HAL及同机音频只读来源。先启动过滤后的连续内核日志，再通过原厂 init (`vendor.audio-hal`) 停止并验证原 PID 已消失，唯一一次写入 `normal_init=arm`，验证 `armed`，普通 init start 一次，确认实际新 PID 和 kernel `consumed`。每次 boot 的主机 attempt 文件防止误触重复；内核权威 one-shot 同样防重。所有失败、超时、实际故障或权限拒绝立即停止，不重试，不运行工厂diagnostic命令。严禁自己手动复写arm或直接kill/启动HAL，保留本次日志。完成后仅确认 **真正正常HAL当前启动的** V3注册和释放链。内核保护仍独立决定是否允许实际输出。

脚本明确提示普通播放后，在手机用正常播放器低音量播放20–30秒并暂停。观察实时 PCM42注册、可读的实际 substream `state/hw_ptr/appl_ptr`、真正 AXI/DSP/AFE/ASM/ADM ACK、paired amp readback，不能把注册、状态不可读或软件 ACK 当实际听到声音。`PCM42_CAPTURE_REGISTRATION=PRESENT` 只表明确已注册；`PCM42_CAPTURE_ACTIVITY=UNKNOWN` 意味状态节点不可读，不是功能不存在。实际扬声器是否有声、是否失真，由你亲耳确认。脚本不修改PCM或音量控制、不播放测试信号、不调用保护门禁。任何故障即暂停播放，不重复操作。

## 3. 返回文件

只需发送当前生成的 `Flame-R15-Persist-*.txt`、`Flame-R15-NormalAudio-*.txt` 与 `Flame-R15-NormalAudio-*-live.log`。不要发送 `audio.cal`、原厂镜像、原始私人日志或 `.stderr.log`。报告中包括正常 HAL、当前真实软件协议、PCM42、原有 remoteproc/振动、电池/USB充电的实际观测结果。若第1步 STOP，只发送第1个报告即可，勿继续执行第2步。

若仅需被动验收（不启动/停止任何服务，不 arm，不 mount）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-AudioNormal-R15.ps1 -Serial FLAME618 -Root -ObserveSeconds 30
```
