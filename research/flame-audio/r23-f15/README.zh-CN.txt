Pixel 4 flame  ·  R23 F15 联合测试版
仅适用于已解锁的 PixelOS 17.0 20261213-2010，当前槽 b。实机出声、无闪切换及 USB 实际速率待验证。

先备份数据并保留旧版 F10 vendor 和旧 RAM 包，确认可以进入 fastbootd。解压到 platform-tools 下独立的 F15 目录，避免覆盖旧 kit。只接这一台手机。
1. 在 Android 已授权 ADB 下执行 adb reboot fastboot 进入 fastbootd。若已在原厂 bootloader，可执行 fastboot reboot fastboot。
2. 运行 01-Flash-F15.cmd。核对后输入 FLASH-R23-F15。只写 vendor_b，完成后返回原厂 bootloader。失败时不要继续启动。
3. 在原厂 bootloader 运行 02-Boot-F15.cmd。临时加载内核，不写 boot。以后重启若要用此内核，需要重跑 02。
4. 进入桌面后等约 20 秒，断开蓝牙音频，先调低铃声音量，再到设置里点选铃声。不要运行之前的挂载、重启音频、功放解锁脚本。若有爆音、失真或异常发热，立即停止播放并关机。
5. 保留 90 Hz 和自适应刷新设置，滑动列表后停下。可选运行 03-Check.cmd，按提示滑动，记录 F15-时间.txt。脚本只读，不切 root。SurfaceFlinger 周期约 11111111 或 16666667 纳秒分别对应 90 或 60 Hz，不能证明面板实测。USB 的 maximum_speed 是上限，current_speed 是当前协商速率。
回退时把自己保存的 vendor_Flame_R23-F10.img 放在本目录，进入 fastbootd 运行 Restore-F10.cmd，输入 RESTORE-R23-F10，成功后用原先对应的 RAM 包。本包不含旧镜像。RAM 启动不会撤销已写入的 vendor。不要切槽、刷 boot 或清空数据。
