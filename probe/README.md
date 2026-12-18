# Internal GPU integration build

This CI artifact only exercises hardware enablement. It does not boot the Android desktop. Do not distribute as a desktop release.

# Flame V7 · PixelOS B 槽用户空间测试

仅供已解锁的 Pixel 4 小屏，当前活动槽必须为 B。解压到 Windows platform-tools 目录，在原厂 Fastboot 界面连接手机，运行

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Probe.ps1 -Boot

临时启动 U-Boot 和 Linux 6.18，约 120 秒自动重启。请保留 probe-v7-*.log。不要刷写镜像或切槽。异常发热时长按电源键重启。

V7 不启动 Android 桌面。只读挂载四个逻辑分区，在 RAM 中提供临时 data 和隔离的 Binder 设备。joined=15 表示四个挂载点已就位。apex_* 为挂载结果，0 成功，负数是错误码。toybox、dalvik 和 deps_* 是进程退出码，0 成功，-1 超时，127 表示找不到程序或解释器。deps_* 仅检查链接依赖。init_rpc=ok 仅表示 init 子进程回应了测试请求。exec7=done 表示测试已跑完，仍需检查每项结果。QEMU 使用合成分区、模拟程序和测试 APEX，不能代替真机验证。
