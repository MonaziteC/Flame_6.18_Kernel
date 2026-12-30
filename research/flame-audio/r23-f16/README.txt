Pixel 4 flame R23 F16，使用已刷好的 F15 vendor 和槽位 b。
解压到 platform-tools 下的新目录。进入原厂 bootloader（adb reboot bootloader），运行 01-Boot-F16.cmd。只做 RAM 启动，不刷写分区。
进桌面后等约 20 秒，调低音量，在设置里点铃声。不需要手动重启音频。若有异常噪音立即停止播放。
若无声，在当前开机运行 02-Audio.cmd。仅在可信电脑上输入 YES 临时开启 adb root，按提示再次点铃声，保持连接直到恢复，返回 F16-Live-*.txt。
回退时回原厂 bootloader，用原 F15 的 02-Boot-F15.cmd。无需重刷 vendor。
本版只修复启动播放失败后的一条恢复路径，不改显示、USB、音量上限或 SELinux。未做实机出声验证。
