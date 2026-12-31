Pixel 4 flame · F25 R4 传感器与 Google Camera 工程候选
仅用于已经运行 R3 的解锁 Pixel 4。未在实机验证，未证明 Google Camera 兼容或传感器可用。不支持 Pixel 4 XL。需要系统已安装 com.google.android.GoogleCamera，包内没有相机 APK。保留可回退的 R3 原包、重要数据备份和可用 recovery。
首次测试只需新的 vendor_b 和原先的 RAM 启动镜像。两张 RAM 镜像与 R3 完全相同，内核后缀依旧是 camssc-r2。脚本不写 boot、persist 或 system。不改音频、SELinux 策略、USB、马达和刷新率。
1. 解压到 platform-tools 下单独的 R4 目录。电脑只接这一台 Pixel 4，使用验证过的数据线。关闭其他 ADB 任务。以下命令在 platform-tools 中执行。
2. 正常运行 Android 时先执行 .\adb.exe -d reboot bootloader 。如果已在原厂 Fastboot Mode，跳过此命令。先确认 .\fastboot.exe devices 正常。若此前用的是未改动的 A 槽 recovery，依次执行 .\fastboot.exe set_active a 和 .\fastboot.exe reboot fastboot 。已处于可用 fastbootd 时无需切槽。任何错误即停，切勿用 --force。
3. 在 fastbootd 环境运行 01-Flash-F25-Camera-SSC-R4.cmd。确认写入目标为 vendor_b 后输入 FLASH-F25-CAMSSC-R4。成功后会回原厂 bootloader。
4. 执行 .\fastboot.exe set_active b 后运行 02-Boot-F25-Camera-SSC-R4.cmd 临时启动。
5. 进桌面，解锁，确认电脑已授权。仅在可信电脑上运行 03-GoogleCamera-SSC.cmd。它会临时 adb root 检查状态，尝试恢复原 UID。它不会改动校准文件或手动启动 DSP。motion 是临时的 Android ARM64 命令行工具，仅订阅加速度计和陀螺仪 4 秒并统计事件，不访问相机，运行后删除。此时轻转手机。
6. 脚本向原版 Google Camera 授予相机权限，麦克风权限默认不授予，按回车跳过，输入 MIC 才授予。授权会保留，可在系统设置中撤销。按提示用后摄手动拍一张照片，确认实时画面、保存成功且能打开成片，保存完成才输入 OK。脚本将关闭并重新打开 Google Camera，重开成功再输入 OK。失败或闪退时按回车结束。脚本不代按快门，不读取照片内容，不删除原有照片。
7. 返回同目录 Flame-R4-*.txt。包含服务状态、驱动和相机相关日志、新增图片的媒体库元数据及实测反馈，分享前请查看。若中途断线，重新连接后执行 .\adb.exe -d unroot。
回退：把原版 vendor_Flame_R23-F25-Camera-SSC-R3.img 放在 R4 目录内，按步骤 2 进入 fastbootd，运行 Restore-R3.cmd 并输入 RESTORE-R3，然后执行步骤 4。回退仅恢复 vendor，不影响相机权限。
