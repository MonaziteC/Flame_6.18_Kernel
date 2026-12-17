# Pixel 4 迁移初查 · 2026-12-18

目标设备为 flame。当前 PixelOS 17 的构建号、对应源码提交、内核配置及 vendor 模块清单尚未核实。

## 已核对的公开源码

- [Linux v6.18 的 Qualcomm DTB 清单](https://github.com/torvalds/linux/blob/v6.18/arch/arm64/boot/dts/qcom/Makefile) 包括 SM8150 HDK、MTP、Surface Duo、两款 Xperia，没有 sm8150-google-flame.dtb。需要单独检查 ACK 构建产物 boards.txt，并核对 postmarketOS 设备树引用的绑定和驱动。
- [LineageOS coral 共用配置](https://github.com/LineageOS/android_device_google_coral/blob/HEAD/BoardConfig-common.mk) 指向 kernel/google/msm-4.14 和 floral_defconfig，使用 Image.lz4、4096 字节页和 DTBO。这里只把它当作相关设备的参考。不能据此确定 PixelOS 的启动镜像格式。
- [Android KMI 范围](https://source.android.com/docs/core/architecture/kernel/stable-kmi) 不覆盖跨版本的 4.14 模块。逐项确认源码、固件和用户空间接口，再决定驱动迁移方案。

## 后续验证

| 阶段 | 需要的证据 | 通过条件 |
| --- | --- | --- |
| 通用编译 | ACK_SHA、gki.config、构建日志 | arm64 Image 和模块成功，复测固定同一 SHA |
| 设备引导 | 对应 ROM 的 boot、dtbo、命令行及内核配置 | 验证内存布局、控制台、USB 和只读 UFS |
| Android | init 文件、fstab、模块、设备节点和 VINTF 清单 | 验证 Binder、SELinux、KeyMint 与数据解密 |
| 图形 | 实机 GPU 节点、EGL、gralloc 和 composer | 验证 SurfaceFlinger 合成、触控及刷新率 |
| 日用 | 分项测试记录 | 通话、相机、音频、温控、充电、休眠和生物识别 |

仅有通用 Image 时不生成 boot.img。未完成数据解密验证前，测试环境不挂载用户数据分区。
