# Flame V29 R16：正常音频验收

R15 真机已正常进桌面，充电图标正常。它的原厂 `persist/audio/audio.cal` 实际存储 **32 字节、单硬链**；原厂音频 HAL 的真实实现只读取和提交前 24 字节。R16 匹配这一真实 ABI，原厂文件仍保持原样，既不修改，也不导出内容。Windows 实时日志的 27 字节启动标记缓冲问题也已修正。

**以下仅用于对应 R16 RAM 包，旧 R15 不要重新测试或 arm。** 在解包目录的 PowerShell 里运行，`adb.exe` 在当前目录或 PATH。保持已正常起机、SELinux Enforcing、四个 remoteproc 正常及现有 vendor 不变。脚本会在任何挂载或二次服务启动之前检查新内核实际只读 ABI 参数 `storage=24,32 read=24`。不刷机、不改安全策略。

## 1. 准备真实原厂校准的只读 audio 子目录

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Prepare-PersistReadOnly-R16.ps1 -Serial FLAME618 -Root -PrepareReadonlyPersist
```

只允许真实 RO 原厂 `persist` GPT 分区以独立 `ro,noload,nosuid,nodev,noexec,noatime` ext4 挂载，并仅 bind 原厂 `/audio` 到已确认空的 `/mnt/vendor/persist/audio`。保留原有 `data`、`secnvm` 等现有目录。实际同原 inode/真实只读 mount/SELinux 标签、单硬链、精确24或32字节存储始终是强制检查，源码/目标实际尺寸必须相同。不会读、打印、复制原厂校准内容。收到 `PERSIST_READONLY_SOURCE_METADATA_OK=1` 才进入下一步；出现 STOP 就只发本次准备报告，不要再操作。

## 2. 单次启动正常 HAL 并观察实际出声

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-AudioNormal-R16.ps1 -Serial FLAME618 -Root -StartNormalHal -ObservePlayback -ObserveSeconds 60
```

脚本先持续采集经过严格筛选的真实内核日志，必须直接看到当前仍打开的直播文件中 `LIVE_TRACE_READY=1`。再核验正常系统、原厂校准元数据、kernel 未 arm、真实 vendor.audio-hal PID 及四个 remoteproc。按普通 Android init 合法 stop → 确认旧进程消失 → arm一次 → 普通 init start → 新 PID 和内核 consumed。真实失败/权限拒绝/超时即停止，不重试；不会强制播放、改 mixer、SELinux 或保护门禁。仅在本次真实 V3 注册和释放证据满足后，脚本才提示你使用正常播放器，以低音量播放20–30秒后暂停。实际是否有声、有无失真，请亲耳确认。

## 3. 发送结果

- `Flame-R16-Persist-*.txt`
- 如果第一步通过，`Flame-R16-NormalAudio-*.txt` 及 `Flame-R16-NormalAudio-*-live.log`

不要发送 `audio.cal`、原厂镜像、全量私人日志或 `.stderr.log`。若只有想对正常系统进行被动观察（不 mount、不停止服务、不 arm），执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-AudioNormal-R16.ps1 -Serial FLAME618 -Root -ObserveSeconds 30
```
