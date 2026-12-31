Flame F25 R6 / Camera + SSC 增量测试包
仅替换 R5 vendor 的六个文件；内核、DTB、RAM 引导、音频基线全部保持原样。
适用原始 R5 vendor SHA256:
0432b2bbf8d3fc7412b8575f97721a00062217d137ea9cb5dfe14ff5c43c35e0
生成 R6 vendor SHA256:
4453e85cd399020db6395be6e7e5cbe4f3790299f0de2a72adcb16576b908cfa

1. 将本 ZIP 全部文件解压到独立子目录 platform-tools\Flame-R6；不要覆盖 R5 包或原始 R5 vendor.img。
   PowerShell (已经在 platform-tools 目录)：
   Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
   powershell -ExecutionPolicy Bypass -File .\Flame-R6\Flash.ps1 -BuildOnly
   如果提示，请拖入原始 R5 vendor.img 的完整路径。保留 R5 原件。校验不匹配就停止。目标盘至少留 1.1 GB 空间。
2. 手机正常 Android 状态，只连接这一台手机，每条命令成功后再执行下一条：
   .\adb.exe reboot bootloader
   .\fastboot.exe getvar product
   确认 product: flame 后执行：
   .\fastboot.exe set_active a
   .\fastboot.exe reboot fastboot
   等待 fastbootd；确认 .\fastboot.exe devices -l 能看到设备，否则停止。
   .\Flame-R6\01-Flash-R6.cmd
   按提示输入 FLASH-F25-CAMSSC-R6，脚本仅写 vendor_b。
   不要手动刷 vendor_a。脚本成功后按提示回到 bootloader。
   .\fastboot.exe set_active b
   .\Flame-R6\02-Boot-R6.cmd
3. 开机先试听音频，确认之前正常功能；再试自动旋转、亮度、靠近感应，
   不要提前打开 Google Camera，直接运行：
   .\Flame-R6\03-Collect-R6.cmd
   需要本机 Python 3.8+（无需 pip）；按照屏幕提示移动手机、启动相机、预览和拍照。
   采集脚本有时限；发回其最后打印的 TXT 路径对应文件。
   不要求修改 /system、SELinux、persist，也不会读取个人相片。若你强制中止采集且原先不是 root，请执行 .\adb.exe unroot。
4. 若需要恢复，进入 A 槽 fastbootd，运行 .\Flame-R6\Restore-R5.cmd，
   按提示恢复原 R5 vendor_b，然后 set_active b 和原 RAM 引导。

R6 修复了实际 R5 日志所暴露的 SSC 文件路径与 SUID 更新问题，
新增短时真实 QMI 取样与 Android 感测验收。针对 GCam HWUI/EGL崩溃，
新增经验证的 DRM 枚举后备路径；相机完整帧中间内存显著降低。
硬件最终功能必须以实机为准。
