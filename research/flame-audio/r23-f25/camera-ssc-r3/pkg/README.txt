Pixel 4 flame · F25 Camera + SSC R3 实验包
R2 现场仅证明系统枚举了后摄 0。未验证预览或原生传感器。保留出声的 R2 内核和两张启动镜像。
可以先在 R2 直接执行 03-Preview.cmd 测相机。授权后自动请求 Camera2 后摄 0 的 640×480 预览。保存按钮只存预览帧，不能代表原生全分辨率拍照。无网络权限。可从设置卸载 Flame R3。
R3 vendor 修正原厂 overflow 所有权检查和 RAM 副本归属，停用反复退出的旧 vendor.lowi 自动启动入口。保留专用监听器与门控，未改相机 HAL、音频、SELinux 或 persist。旧监听器的其他依赖尚未在真机验证。
刷写有风险，保留完整 R2 和可用恢复环境，备份重要数据。仅适用于已有 R2、已解锁的 flame。请解压到 platform-tools 下独立的 R3 子目录，仅连接这一台设备。
1. 在 platform-tools 里运行 .\adb.exe -s FLAME618 reboot bootloader
2. 如此前用 A 槽 recovery，在原厂 bootloader 中执行 .\fastboot.exe set_active a 再执行 .\fastboot.exe reboot fastboot 进入 fastbootd。若 B 槽 fastbootd 可用，可省去切 A。遇错即停，不用 --force。
3. 运行 01-Flash-F25-Camera-SSC-R3.cmd 核对提示后输入 FLASH-F25-CAMSSC-R3。脚本只写 vendor_b，成功后回原厂 bootloader。
4. 在原厂 bootloader 执行 .\fastboot.exe set_active b，然后运行 02-Boot-F25-Camera-SSC-R3.cmd 临时启动。内核版本仍显示 r2，符合预期。
5. 进桌面解锁后运行 03-Preview.cmd，允许相机，轻转手机，看画面及两项计数。若失败，保持应用前台运行 04-Collect.cmd，临时 adb root 并尝试恢复原 UID。日志在 platform-tools，分享前检查设备信息。
回退时将原 R2 完整 vendor_Flame_R23-F25-Camera-SSC-R2.img 放到本目录，照步骤 1、2 进入 fastbootd，运行 Restore-R2.cmd 输入 RESTORE-R2，再做步骤 4。严禁把本包用于其他机型。
