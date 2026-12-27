# 只做开机对照，禁止执行模块加载步骤

本分支只验证不开机枚举 Venus 时能否稳定进桌面。原实验分支的说明仅供代码审计。不要运行 venus-manual.sh 1 或 2。

从卡死那次构建取出未拼接的原始 DTB，使用同一份内核、ramdisk、U-Boot、启动参数和 vendor。不要从当前 develop 重新构建，也不要刷写分区。

```sh
bash scripts/venus-dtb-control.sh failed.dtb control.dtb
```

在现有打包流程中只用 control.dtb 替换 2-ram.img 内的 DTB。保留原始文件。核对打包后提取的 DTB 与 control.dtb 的 SHA-256，并确认 Image、ramdisk 未变化。脚本需要 dtc、fdtget、fdtput，拒绝覆盖已有输出。

从 RAM 启动前开始连续记录串口或 ADB 内核日志。观察桌面至少 5 分钟，复核 ADB、四个 remoteproc、SELinux 和原有外设。检查 /proc/device-tree/soc@0/video-codec@aa00000/status 为 disabled，且 /sys/bus/platform/devices/aa00000.video-codec 不存在。若还卡死，下一次对照仅撤掉内建 VIDEOCC 的 MVS 修改，保留同一份 control.dtb 和模块配置。若稳定，保留内建驱动对照，下一次单独验证开机后的设备枚举，不要同时触发 PAS。

原实验记录见提交 6ece9ae。此对照没有实机验证，不能证明任何故障根因。
