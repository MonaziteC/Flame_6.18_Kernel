# R14 正常 HAL、音频、充电一次性实机验收

保持原 vendor，不重刷、不要手动改 mixer/SELinux/音频保护。将
Prepare-PersistReadOnly.ps1、Test-AudioNormal.ps1 放在现有 adb.exe
所在 platform-tools 目录，进入新 R14 桌面。

## 1. 原机真实 per-unit 校准源准备（仅授权原始 persist 严格只读）

    .\adb.exe devices -l
    powershell -NoProfile -ExecutionPolicy Bypass -File .\Prepare-PersistReadOnly.ps1 -Serial FLAME618 -Root -PrepareReadonlyPersist

已有同原分区、严格只读、三方 namespace 可见的 mount 时只验收，不重复挂载；
原分区 absent 时只在现有 Android 权限允许、init/真实 HAL 与 shell 同
namespace、唯一 GPT PARTNAME=persist/物理 ro=1 及原位置正确，且无其他
挂载、原目标为空的情况下，执行一次标准合法 RO ext4 mount
（ro,noload,nosuid,nodev,noexec,noatime）。不改变 BLKROSET/SELinux，
不读取校准内容、不散列、不上传、不拷贝、不改原厂文件、不改 handoff9.h。
被拒绝立即 STOP，不绕过。如果 metadata 检查成功，输出
PERSIST_READONLY_SOURCE_METADATA_OK=1；它不是驱动实际校准验证成功。
失败只发回 Flame-Persist-*.txt 元数据报告，不能提供音频原厂校准文件本体。

## 2. 正常音频 + 充电状态一起采集

如果第1步成功，使用这一条正常被动观察命令：

    powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-AudioNormal.ps1 -Serial FLAME618 -Root -ObservePlayback -ObserveSeconds 60

脚本开始实时采集与 BEFORE 快照后会提示。在手机上用普通 Android
音频播放器以低音量播放20–30秒，再暂停；不要手动启动 PCM42、
tinyplay/tinycap、任何实验 control、修改 Instance ID 或强制解除静音。
若系统拒绝播放、出现保护故障、异常发热/声音立即暂停，不强制重试。
平时使用正常的 USB 充电连接（连接状态可在采集窗口改变），报告中的
dumpsys battery 和真实 power_supply type/status/online/present
会同时记录。脚本不修改充电设置、不启动播放，只观察实际行为。

如果第1步被合法策略拒绝，请只运行读取状态的版本、不主动试音：

    powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-AudioNormal.ps1 -Serial FLAME618 -Root -ObserveSeconds 30

脚本记录真实 HAL 类型39注册与MAP/REGISTER/UNMAP释放、原校准源接受、
实际 AFE RX/TX源及拓扑/配置ACK、保护组开关/START/STOP ACK、真实VI
报告匹配、实际综合health gate、普通 ASM/ADM 及RX BE借用、真正双
功放unmute/close readback、PCM42与播放PCM实际状态/计数、充电和
四remoteproc/振动。只保留白名单安全事件，不保存原始音频、校准、
寄存器值、DMA地址、完整原始logcat/dmesg。fault只输出事件分类。
实际听到声音仍需要本人告知；任何仅有 ACK、PCM running、驱动健康
状态或双功放readback，均不能单独证明实际可听的输出。

请发回：
- Flame-Persist-*.txt
- Flame-NormalAudio-*.txt
- Flame-NormalAudio-*-live.log
- 你实际听到的情况：双扬声器是否有声音、是否有杂音、暂停是否正常；
  充电指示有/无。不要上传校准文件或本地 *.stderr.log。

临时adb root仅在明确 -Root 时启用并尝试恢复原状态；没有远程播放、
没有修改保护或刷机操作。两个脚本及21+10项真实shell fixture/静态
检查通过；尚未在本版R14实机执行，不能事先宣称音频已正常。
