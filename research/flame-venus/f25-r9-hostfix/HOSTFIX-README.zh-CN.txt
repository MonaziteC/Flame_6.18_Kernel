R9 Windows 宿主脚本热修复，仅解决 adb get-state 输出 device 但退出码空白的问题。
没有修改、刷写或新增任何内核、DTB、vendor、固件、模块或设备权限。保留原 R9 包和所有日志。
只覆盖本次修补文件至现有 platform-tools\Flame-R9；旧失败在读-only get-state，
没有开始 gate 时，无需重启或重新刷写。原脚本一次性门禁仍在；若已有 gate attempt，绝不删除 marker 重试。
从 platform-tools 目录运行：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R9\Test-R9-Venus.ps1 -Serial FLAME618 -CandidateLockSHA dbb2c7d5fb6bc9e8ce71dd54b5fce69fe7348e3d3672afe1eac9de6d2dfb0645
如果实际序列号不是 FLAME618，使用实际已授权设备序列号。跟随原有 ROOT（仅需要且授权时）与 VENUS456 提示。
新脚本由 Windows .NET Framework 直接持有并等待 adb 子进程句柄，双通道并行泵送日志，
必须获得实际数字退出状态并排空 stdout/stderr；超时或排空失败会非零退出。不会根据 device 文本臆造返回 0。
不改变 Android C2 OFF、SELinux Enforcing、模块和固件 SHA、同boot/slot/PID、gate顺序或真实帧门禁。
若修补后仍 STOP，保留这次日志，不要盲目重试，不要热卸载、重刷或禁用SELinux。
