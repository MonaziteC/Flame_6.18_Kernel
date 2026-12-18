# Pixel 4 6.18 临时引导测试

仅限小屏 Google Pixel 4（flame）。这是实验性诊断，不会启动 PixelOS 桌面。未完成真机验证。测试前备份重要数据，备好当前 ROM 原包和恢复方式。使用已解锁设备、足够电量、可靠数据线和最新 Android Platform Tools。锁定设备请停止，不要为了本次测试执行解锁。不要在过热、充电异常或无法接受启动失败风险的设备上测试。

## Windows

解压整个包，断开其他手机。手机关机后按住音量下和电源进入原厂引导程序的 Fastboot Mode。不要进入 fastbootd。电脑在本目录打开 Windows PowerShell。

1. 运行 `.\Probe.ps1`。默认仅校验文件和设备，检查通过也不会发送镜像。
2. 确认准备好后运行 `.\Probe.ps1 -Boot`。不要插拔其他 USB 设备。脚本仅使用 fastboot devices、getvar、boot。不会主动刷写分区、切换槽位或执行解锁。
3. 第一阶段为临时 U-Boot，可能需要单独的 Windows fastboot 驱动。只有识别到 U-Boot 才会发送第二阶段。第二阶段使用独立 RAM 根文件系统，无交互终端。屏幕可能无显示。Windows 若没有自动捕获，可以在设备管理器查看新 USB 串口，使用 115200 8N1 读取。
4. 若成功，当前目录 probe-v6-*.log 会收到 FLAME RAM 行。内核版本应为 6.18.x。sd_nodes 大于零且 ro=verified 代表当次扫描到的 sd 块设备全部报告只读。wdt=active 代表看门狗已打开并成功喂狗。pending 或 missing 要保留日志，不能判定成功。
5. 诊断程序运行约 120 秒后请求重启。早期引导挂起时计时不会生效。若 3 分钟仍未恢复，长按电源约 30 秒尝试强制重启，必要时音量下加电源回原厂引导程序，选 Start。异常发热立即停止。不要选择擦除或重置。回到 PixelOS 后确认数据和系统正常。

只需反馈 probe-v6-*.log 或失败阶段与报错，隐去设备序列号。不能将这两个镜像写入 boot、dtbo 或其他分区。第一阶段为 v0，第二阶段为 v2，仅供前者加载。

## 验证范围

未挂载用户分区。只读标志由 PID 1 启动后逐个设置，无法保证引导程序、固件或内核早期绝无写入。USB 仅输出诊断，无 ADB、SSH 或存储导出。不要把虚拟机结果当成手机验证。参考 [flame 引导记录](https://github.com/derekross/omarchy-mobile/blob/main/device/flame/BRINGUP-M1.md)。完整构建脚本与上游版本见 [开发仓库](https://github.com/MonaziteC/Flame_6.18_Kernel/tree/develop/probe)。

## 第二版 USB 诊断

临时引导器使用 18D1:4EE0。若无法识别，保留 usb.log。不要在第一阶段失败时直接发送第二阶段镜像。Windows 驱动匹配与真机重新枚举仍需测试。

## 第三版诊断

保持第二版 U-Boot。Linux 使用单功能 CDC ACM（0525:A4A7，设备类 02/02/00），Windows 端记录第二阶段 USB 枚举状态。启用引导程序遗留帧缓冲控制台，显示依赖实际硬件交接。若没有串口输出，请拍下手机屏幕，并保留 usb.log。正常计时从 Linux 诊断程序开始运行算起。

## V4 传感器和总线

沿用已在小屏真机验证的 V3 内核、DTB 和临时 U-Boot，只调整 RAM 根文件系统与 Windows 采集。正常情况下等待自动重启。保持 USB 连接。请回传本次新生成的 probe-v6-日期-时间.log。

- mods 按顺序记录 GPI DMA、GENI I²C、MAX17201、TSENS、GENI SPI 的模块加载 errno。零表示内核接受模块，仍需看驱动是否绑定及读数。
- bat_pct 为电量百分比，uV 为电压微伏数，bat_dC 为电池温度十分之一摄氏度。NA 表示未读到。
- zones 为读到有效温度的热区数量，hot_mC 为当次最高温热区和毫摄氏度。传感器约每两秒取样一次。
- touch=spi 表示 SPI 设备已枚举，bound 表示已有驱动绑定，均不证明触摸事件已通过。此版不包含 FTS 固件更新。render 只检查渲染节点，GPU 与 GMU 保持关闭。
- sensors=waiting/worker_exit/stale 分别表示尚未收到读数、进程退出或超过六个循环未更新。传感任务与存储检查、喂狗分开执行。

## V5 一次测试

看到 V5 诊断后等待约 15 秒，用单指连续划动，再用两指同时滑动数次，分别短按音量加和音量减。不要长按或组合按键。等待约 120 秒自动重启。请保存 probe-v6-*.log。只统计事件数量，不记录触摸坐标。出现异常发热则结束测试。

- more 的顺序为 CPUFreq、PMIC 按键、RTC 和 ST FTM5。零仅表示模块加载成功。触摸沿用控制器现有固件，已将驱动自动升级路径改为感测初始化，并禁用 flashProcedure 与 flash_burn。
- contacts 为新增接触累计，peak 为同时接触峰值，frames 为触摸同步帧数，drops 为同步丢失次数。vol_up 和 vol_down 统计按下次数。
- cpu_mask 是实际调度到的核心位图；kHz 为 CPU 0、4、7 的策略报告频率，idle0 为 CPU0 第一个空闲状态累计次数。rtc 为硬件时钟秒数，未校准。binder 为独立 binderfs 上 ioctl 返回的协议版本。
- uA 是电量计电流读数，full_uAh 和 design_uAh 是电量计报告的满充与设计容量。status 缺失时不判断充电状态。不改变充电策略。
- fb 为帧缓冲尺寸和位深。render、wlan、bt、audio、camera 只做节点枚举，不能据此判断硬件功能正常。GPU 和基带未启用。未挂载 Android 分区。

## V6 直接测试

不需要先跑 V5。保留 V5 全部检测。原厂 fastboot 查询 current-slot，结果跟随每条诊断记录。仅在已有只读块设备的情况下查找 GPT super。检查 LP geometry、主副元数据和表的 SHA-256。支持单 super、线性 extent、A/B 标准命名。使用只读 device-mapper，ext4 禁用日志回放，EROFS 只读。仅检查 system、system_ext、vendor、product 文件，不访问用户数据、密钥或 metadata 分区。不应用 OTA 快照，不验证 AVB，不执行机内系统代码。未使用槽位为空可能正常。

a_init、a_app、a_sm、a_sf 等为 A 槽 ARM64 ELF 头检查，b 前缀对应 B 槽。linker=symlink 只说明链接存在。hal 三位依次为 VINTF manifest、Adreno GLES 和 Vulkan 库，按指定路径探测。runtime 和 art 只检查固定名称的 APEX 文件。0 不代表其他路径一定缺失。err 后为 errno。bionic=ok 和 binder_ndk=8 表示 RAM 内独立 NDK 静态程序运行并读取 Binder 版本。没有 Android 属性服务时 android_props=absent 正常。请回传 probe-v6-*.log。
