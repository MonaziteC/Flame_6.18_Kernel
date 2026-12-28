Pixel 4 flame · V29r8 R21 音频重建测试包 · 仅限原有 PixelOS 17 测试环境，已解锁，活动槽 b

此包基于 622a7c4 重编。真机能否正常出声未验证。先备份重要数据，保留原 R17 vendor 和 R20 启动包。
请只连接这一台手机。将 Windows platform-tools 放到本目录的 platform-tools 子目录或 PATH。请完整解压，勿混用旧脚本。
本包不含用户校准数据。关闭其他 ADB 主机和无线调试，只在可信电脑使用。02/03 需要临时 adb root，请勿中途关闭窗口。

1. 解压你提供的 RAR，把 vendor_618_v29r5_R17-native-audio-AOD.img 放在本文件旁。运行 00-Build-Vendor.cmd。
   只有 VERIFIED 或 Already verified 才继续。脚本只写新副本。原件不要删。
   新文件 vendor_Flame_R21-Rebuild.img 的 SHA256 应为
   3b5e56e51aa715ea3e12e3c9f70952537e763195c298cf47b7d31e369cd9e4dc

2. 先进入 fastbootd。若已在原厂 bootloader 的 fastboot 界面，可用 platform-tools 中的 fastboot reboot fastboot。
   在 fastbootd 运行 00b-Flash-Vendor.cmd。确认设备与镜像后输入 FLASH-R21。此操作会覆盖 vendor_b，失败可能无法启动。
   若设备、槽位或分区检查失败就停下，保留屏幕输出。不要切槽、擦除数据、改 vbmeta 或强行跳过检查。
   写入成功后返回原厂 bootloader。只需刷一次 vendor。不要把 kit 内镜像刷入分区。

3. 在原厂 bootloader 运行 01-Boot.cmd 临时启动。进桌面等至少 120 秒，确认 USB 调试可用。不要主动播放声音。
   运行 02-Prepare-Persist.cmd，确认通过后运行 03-Test-Normal-Audio.cmd。任何 STOP 都先停，保留日志。
   只有脚本提示 PLAYBACK 后才播放。先把媒体和铃声音量都调到很低，手机远离耳朵。
   第一次用本地播放器放普通音频 15 至 20 秒，停止并退出播放器。听到才回答 y。没听到选 n 并停下。
   第二次等提示后在设置里预览铃声再停止。出现爆音、失真、异常发热立刻停止播放并关机。不要重复启动 HAL 或强制打开功放。
   请返回 Flame-R21-Persist、Flame-R21-NormalAudio、live 和 native-live 日志，以及是否听到声音。USB 异常再运行 04。
   如异常中断，请在可信电脑执行 adb unroot。请勿关闭 SELinux，勿手工改 persist。

回退
   保留 R17 原件。进入 fastbootd，在本目录执行
   powershell -NoProfile -ExecutionPolicy Bypass -File .\Flash-Vendor.ps1 -Rollback
   输入 RESTORE-R17。成功回到 bootloader 后使用之前的 R20 RAM 包。单纯重启不会撤销 vendor_b 的变更。

验证范围
   R21 原有 107 项源码摘要、配置、DTB、加载器和 ramdisk 已核对。97 个内核模块已编译，8 个启动模块的 420 项引用与 PID1 交接通过。
   HAL 使用本地 LLVM 19 和 Android r28c 头文件重建，省略可选 Power HAL 性能提示和未启用的扩展 HIDL 注册调用。低延迟与功耗尚未验证。
   保留保护伴随库及 513、514、双 VI 和 MM1 Q31 修复。R17 vendor 策略只追加 memfd_class。已检查增量回放、文件系统、文件标签和离线策略编译。
   尚未在手机上执行刷写脚本。启动、策略实际加载、DSP 响应及物理出声均需实测。请勿用作日用版本。
