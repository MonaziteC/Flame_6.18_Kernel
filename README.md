# Flame 6.18 Kernel

Google Pixel 4（flame，SM8150）上的 PixelOS 17 内核移植实验。目标是保留 Android 用户空间，从厂商 4.14 迁移到 [Android Common Kernel 6.18](https://android.googlesource.com/kernel/common/+/refs/heads/android17-6.18/)。

**目前没有可刷写镜像，尚未验证真机启动。** 通用 arm64 编译成功仅证明工具链和源码可用。Pixel 4 XL（coral）不在测试范围内。

| 分支 | 用途 |
| --- | --- |
| [main](../../tree/main) | 项目入口，只有通过真机验证的版本才标为稳定 |
| [develop](../../tree/develop) | 编译脚本、补丁与持续集成 |
| [research](../../tree/research) | 硬件接口、兼容性与验证记录 |

## 验证顺序

1. 固定 ACK 源码，构建 arm64 GKI，保存配置、提交号与校验和。
2. 核对 flame 的设备树、引导参数、存储及 USB，使用独立内存根文件系统测试。
3. 确认 Android init、加密存储和显示接口后再评估启动 PixelOS。
4. 分别验证通信、相机、音频、生物识别、充电和休眠。

仓库采用补丁方式管理。外部内核源码保留其原有许可证。请勿提交专有固件、密钥或包含个人信息的设备日志。
