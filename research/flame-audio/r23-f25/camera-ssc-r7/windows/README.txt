Flame F25 R7 Camera + SSC
独立测试包。R6 实机基础传感器正常、GCam EGL 初始化已通；本版尝试修复真实取景尺寸选择。
新内核 release：6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7
内核配置及 DTB 不变，105 个模块全部重编/CRC 校验通过，8 个 RAM 启动模块已更新。
保留 R6 的音频、真实 SSC 路径；移除开机前不必要的额外原始样本查询。
相机增加实际支持的 1024×768 等预览输出，修复 FPS 模板越界；保留真实 18 fps，不伪造能力。
DRM 用原 R5 ELF 的小范围修补替代 R6 全局重编，保留普通应用访问失败时的已实测回退。
尚未真机验证 R7，CHRE/Elmyra、Oslo 不在该启动包内。

适用原 R5 vendor SHA256（不是 R6）：
0432b2bbf8d3fc7412b8575f97721a00062217d137ea9cb5dfe14ff5c43c35e0
生成 R7 vendor SHA256：
be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53

1. 将 ZIP 解压到 platform-tools\Flame-R7，保留 R5、R6 包和镜像。
   在 platform-tools 的 PowerShell中，只连接这一部手机：
   Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
   powershell -ExecutionPolicy Bypass -File .\Flame-R7\Flash.ps1 -BuildOnly
   按提示拖入原始 R5 vendor.img。原件不修改，生成 R7，目标盘至少留 1.1GB。
2. 手机在 Android 桌面：
   .\adb.exe reboot bootloader
   .\fastboot.exe getvar product
   确认 product: flame，再逐条执行（每条成功后才继续）：
   .\fastboot.exe set_active a
   .\fastboot.exe reboot fastboot
   .\fastboot.exe devices -l
   .\Flame-R7\01-Flash-R7.cmd
   输入 FLASH-F25-CAMSSC-R7，脚本只写 vendor_b，成功自动回原 bootloader。
   .\fastboot.exe set_active b
   .\Flame-R7\02-Boot-R7.cmd
3. 进桌面先确认声音和自动旋转，再运行：
   .\Flame-R7\03-Collect-R7.cmd
   先不要打开 GCam；按提示轻转手机、遮挡及放开顶部、处理真实权限弹窗、尝试后摄预览和拍照。
   Python 3.8+，无需 pip。把最终 TXT 发回。一次采集足够。
   不要求修改 /system、SELinux、物理 persist；不读取个人相片。
4. 回退：如果启动失败，到原厂 bootloader，进入 A 槽 fastbootd，用
   .\Flame-R7\Restore-R5.cmd
   按提示仅恢复 R5 vendor_b，不要用 R7 boot kit 测 R5；用原来的 R5 配套启动包，set_active b 后 RAM 引导。
   如需恢复 R6，可用已保留的原始 R6 套件流程（vendor+RAM 配对）而不是覆盖文件名。
