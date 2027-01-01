# Pixel 4（flame）Codec2 与 Airbrush 联合研发包

## 手机上可以检查什么

请在电脑上解压到较短的路径，例如 platform-tools 下的 Flame-Joint。手机正常开机进入桌面，连接一台已授权 ADB 的 Pixel 4，双击根目录的 Check-Flame.cmd。也可以让 adb 位于 PATH。Windows 脚本只读取现状，在脚本旁保存带时间戳的 JSON。报告不含设备序列号或启动 UUID。

- codec2_probe 按可执行文件的 SHA-256 识别已有 R11 或原始 R12 探针。看到 R11 代表手机仍在使用旧探针。匹配文件不能证明解码成功。
- venus 显示驱动当前状态。HFI_READY_UNVERIFIED_FRAME 表示通信已就绪，还需要验证输出画面。
- abc_id_interface 和 abc_cached_result 只检查手动识别入口及其缓存。旧内核通常没有该接口。检查脚本不会触发供电。
- pci_vendor 与 pci_device 分别检查 PCIe 的厂商和设备编号。预期为 0x1ae0 和 0xabcd。unavailable 可能是设备未枚举、节点缺失或读取权限不足。
- 如果开机前后身份不一致、设备错误或连接多台设备，脚本会停止。无需刷机、切槽或修改 SELinux。

## 研发范围

本包不包含 boot、vendor、RAM 引导镜像、可安装内核模块或可执行的新版 Android 探针。不要通过 fastboot 刷入 ZIP。research 下的真机模板仍有构建占位符，不要将它们直接复制进旧版测试包。

Codec2 部分包含 R12 首帧源码、分离 SPS/PPS 与慢速输入补丁、测试素材生成器和模拟用例。未注册全局 MediaCodec 服务。生成真机版本仍需匹配的 Android 17 构建依赖、NDK、R11 复用目标文件和重新核定的候选哈希。

Airbrush 部分包含 S2MPG01 识别、八路电源、PCIe 主控与端点、DMA 和 IRQ 的候选源码。手动入口仅在显式请求后短时接通 PMIC 并读取 ID，需驱动、权限和设备树支持。读数只作观察。全供电、枚举和 DMA 均未开放为桌面后的手动操作。冷启动配置默认禁用。不得根据模拟结果开启硬件。

## 离线复现

Linux 需要 Bash、Python 3、带 libx264 的 FFmpeg、patch 和带 ASan/UBSan 的 GCC/G++。在解压根目录运行以下命令。

    bash research/flame-joint/f25-offline/verify.sh

ARM64 编译另需带 Flame 板级修改的 ACK 源码、基线 .config、Clang 19 及 fdtget。构建脚本需要全新的输出目录。详见 research/flame-airbrush/f25-recovery/README.md。它只构建相关对象和设备树。压缩包不含这些外部构建依赖。

## 本轮验证记录

- 已通过 21 项首帧测试、两种配置各 24 帧输入回放、22 项旧用例及休眠模型检查。驱动和 C2 接口均为模拟边界。
- Airbrush 已通过 45 条供电路径、39 个初始化故障注入点、12 条识别路径、296064 组分段测试和 14 个寄存器模拟场景。
- 主控、端点和 GENI I²C 驱动已完成 ARM64 对象编译和可重定位链接。设备树检查确认冷启动配置关闭、复位脚不占用相机 GPIO102。
- PowerShell 7 使用模拟 ADB 验证了正常读取、错误机型、未完成开机和连接两台设备。没有执行 Windows 真机联调。
