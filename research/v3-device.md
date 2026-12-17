# V3 小屏 Pixel 4 实机记录

[测试包构建](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/50151780436) 使用 U-Boot 临时加载 6.18.39-4k-g3dd93d5f1d92-dirty 和独立 initramfs。

- 用户确认手机显示 Linux 文字。继承的帧缓冲控制台有效，原生面板驱动和 GPU 加速尚未验证。
- Windows 串口采集 35 条连续记录，elapsed=1 至 35，均为 usb=configured、sd_nodes=74、ro=verified、wdt=active。
- 用户手动结束本轮测试，最后一次报告 reboot_in=85。结束原因明确，未验证本轮计时结束重启。
- 只读检查表示采样时已发现的 SCSI 块设备只读标志有效。没有执行 PixelOS 启动、挂载用户数据或解密测试。

后续继续使用已验证的两阶段 U-Boot 方案。V4 首先核验电量计、热区和 SPI 枚举。