Pixel 4 flame，当前槽 b，沿用 F15 vendor。F17 仅临时启动内核，不刷分区。
解压到 platform-tools 下的新目录。用 adb reboot bootloader 进入原厂 bootloader，运行 01-Boot-F17.cmd。
进入桌面后直接低音量试铃声。若能发声，停止后等几秒再选另一首，确认第二次仍可出声。若有爆音、失真或异常发热立即停止，关机。
02-Audio.cmd 只用于失败时采集，不能激活声音。初次无声或第二次无声时在当前开机运行。仅在可信电脑上输入 YES 临时开启 adb root，保持连接到恢复结束，返回 F17-Live-*.txt。请勿手动重启音频服务。
回退用 F16 的 01-Boot-F16.cmd。USB、显示、SELinux 和功放范围无改动。
