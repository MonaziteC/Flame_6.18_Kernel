# Flame 原机 persist 合法只读准备及元数据验收

将 Prepare-PersistReadOnly.ps1 放在现有 adb.exe 的 Windows platform-tools
目录。正常进入 R14 桌面。先只读检查（不挂载）：

    .\adb.exe devices -l
    powershell -NoProfile -ExecutionPolicy Bypass -File .\Prepare-PersistReadOnly.ps1 -Serial FLAME618 -Root

如实际原机 persist 尚未挂载，明确使用你已授权的普通原厂只读挂载：

    powershell -NoProfile -ExecutionPolicy Bypass -File .\Prepare-PersistReadOnly.ps1 -Serial FLAME618 -Root -PrepareReadonlyPersist

脚本仅针对实际 stock by-name persist、唯一 GPT PARTNAME=persist、已经为
物理只读 ro=1 的原 UFS 子分区。目标必须是原厂 /mnt/vendor/persist，
且 /persist 是正常 stock symlink。已有合格 RO mount 仅验证，不重挂。
新建只读 mount 只在当前 shell、init、真实 hal_audio_default service
属于同一既有 mount namespace，原目录为空且无另处同分区 mount 时
才发起一次标准 ext4 普通 mount（ro,noload,nosuid,nodev,noexec,noatime，
禁 journal replay）。现有 SELinux/Android 权限决定是否允许；被拒绝、
namespace 不同、实际 device/ro/source/label 不匹配时停止，不绕过、不尝试
其他路径、不强制 remount、不改变持久存储保护，不执行任何刷机。
临时 adb root 如由脚本更改，结束后恢复原身份。

挂载后需核对三方实际 mountinfo：当前 shell、init、真实 HAL 均可见
同原 block major:minor、ext4 root、VFS 只读安全选项及 superblock ro；
/mnt/vendor/persist/audio/audio.cal 是实际正规24字节文件，原
persist_audio_file SELinux label。**脚本永不读取、散列、复制或上传
cal 内容**；不读取原始块分区。它只验证最低限度来源元数据，真实
cal 数据仍由新内核中的合法正常 HAL provider 自己验证，结果不等于音频
已正常、物理反馈有效或已允许出声。

成功结果为 PERSIST_READONLY_SOURCE_METADATA_OK=1。如失败，请发回生成的
Flame-Persist-*.txt 元数据报告，其中包含明确 STOP。不要重复被权限
拒绝的 mount；不要提供原厂校准文件。若已合法挂载但 HAL namespace
不可见，保持实际物理只读并报告，不自动卸载/remount。

离线 python3 -B test-persist.py：21个实际脚本 fixture/静态测试通过。
云电脑没有真机及 PowerShell 5.1；新流程尚未在实际 Android 权限环境执行。
