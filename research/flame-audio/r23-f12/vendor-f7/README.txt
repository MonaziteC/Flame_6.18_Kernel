Pixel 4 flame V29r8 / R23 F7 vendor + Gemini F12 RAM | 限定实验
仅补全 vendor/etc/audio_policy_volumes.xml 的 5 条 AUDIO_STREAM_ASSISTANT 曲线。
未在 Windows 或手机上验证，可能仍无声或无法启动。请先备份重要数据。
只适用于已解锁、当前 B 槽、现用原版 F6 vendor 的测试机。脚本只校验电脑上的 F6，不会核对手机现有分区内容。
会持久覆盖 vendor_b，其他自定义改动会丢失。不切槽，不刷 boot，不清数据。保留原版 F6。
不要重启音频服务或执行 stop/start。

1. 将文件解压至含 adb.exe 和 fastboot.exe 的 platform-tools，保留原 F12 启动脚本和 kit 目录。
   需自备 vendor_Flame_R23-F6.img、kit/1-loader.img、kit/2-ram.img。电脑至少留 1 GB。
   运行 01-Build-F7.cmd，确认生成 F7 成功再继续。任一检查失败立即停止，不要绕过。
2. 仅连接这一台设备。在 Android 下用此目录的 PowerShell 执行 .\adb.exe reboot fastboot
   等待 fastbootd，运行 02-Flash-F7.cmd，核对设备并输入 FLASH-R23-F7。写入期间不要拔线。
3. 刷写成功返回 bootloader 后，用原 Gemini F12 启动脚本完整启动。若自动返回失败，手动回 bootloader。
   进桌面后设低档非零铃声音量，在设置中选择内置铃声试听，勿贴耳。如果爆音或发热，立即停止。
   无声可选运行 03-Check-F7.cmd，提示 Preview 时再点铃声，约 15 秒后查看 F7-check-*.txt。
4. 回退到原版 F6 时从 Android 再进 fastbootd，无法启动可从 bootloader 执行 .\fastboot.exe reboot fastboot
   在 fastbootd 运行 Restore-F6.cmd，输入 RESTORE-R23-F6，成功后用原配套启动脚本。

SHA-256
F6 ab5a7da5bccbd081ed6b4e4e60fe4754f576b31999018cfa3a15779f839c67e1
F7 2851d1cf1b3cb99afa60f2edc7721486b9d369a1f764f89ca8640196ca604d06
F12 RAM c650b3df54bd9657c8dabf36dbe81f0bb54a8b29bf0a7271f24c531ee1994374
