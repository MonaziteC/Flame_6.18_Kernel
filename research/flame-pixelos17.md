# PixelOS 17 小屏版启动与接口核对

依据 [floral.xml](https://github.com/its-hecker/pixelos-flame-local-manifest/blob/main/floral.xml) 指定的三个提交。它们标识公开构建配方，手机当前安装包的实际版本未核实。本文补充早期 LineageOS 参考记录，设备参数以此处的 PixelOS 配置为准。

## 启动链

- [内核 Makefile](https://github.com/its-hecker/infinity_cnb_kernel_google_msm-4.14/blob/aaaa03e40200825133d21402cad8f2a86939a778/Makefile) 给出 4.14.357。 [floral_defconfig](https://github.com/its-hecker/infinity_cnb_kernel_google_msm-4.14/blob/aaaa03e40200825133d21402cad8f2a86939a778/arch/arm64/configs/floral_defconfig) 启用 SCSI_UFS_QCOM、SCSI_UFS_QCOM_ICE、CRYPTO_DEV_QCOM_ICE、ION、QCOM_KGSL 和 ANDROID_BINDER_IPC。
- [BoardConfig-common.mk](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/938cd7d973142fa13514e3b763a2c1bb7267bbfd/BoardConfig-common.mk) 指定 boot header v2、Image.lz4、4096 字节打包页、boot 内含 DTB、独立 DTBO。分区预算分别为 64 MiB 和 8 MiB。打包页大小不能推导出内核内存页配置。
- [Linux 6.18 sm8150.dtsi](https://github.com/torvalds/linux/blob/v6.18/arch/arm64/boot/dts/qcom/sm8150.dtsi) 有 ufshc@1d84000 和 usb@a600000，对应原命令行中的 1d84000.ufshc 与 a600000.dwc3。仍需核对平台设备命名、供电、PHY、保留内存和板级启用状态。不要直接套用旧 DTBO。

## 两项优先验证

1. [fstab.hardware](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/938cd7d973142fa13514e3b763a2c1bb7267bbfd/init/fstab.hardware) 将 /data 设为 F2FS，含 fileencryption=ice、keydirectory=/metadata/vold/metadata_encryption、formattable。/metadata 是 first_stage_mount 的 ext4，也有 formattable。[device-common.mk](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/938cd7d973142fa13514e3b763a2c1bb7267bbfd/device-common.mk) 把该文件放入首阶段 ramdisk 和 vendor。首次引导用独立 initramfs，避免执行原挂载流程。先只读枚举 UFS，再用隔离测试数据核对 fscrypt 策略、ICE 与密钥加载。能识别分区不能证明可解密。
2. [Vendor 清单](https://github.com/its-hecker/pixelos-flame-vendor/blob/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4/flame-vendor.mk) 包含 libEGL_adreno、libGLESv2_adreno 和 vulkan.adreno，设备配置启用 QTI gralloc4。旧 [KGSL](https://github.com/its-hecker/infinity_cnb_kernel_google_msm-4.14/blob/aaaa03e40200825133d21402cad8f2a86939a778/include/uapi/linux/msm_kgsl.h) 的 IOCTL_KGSL_GPU_COMMAND 与上游 [MSM DRM](https://github.com/torvalds/linux/blob/v6.18/include/uapi/drm/msm_drm.h) 的 DRM_IOCTL_MSM_GEM_SUBMIT 属于不同接口。需验证实际库调用及缓冲区分配路径，不能假定原二进制库可直接复用。

## 下一次构建

记录 ACK_SHA，检查 GKI 配置与模块中 UFS、PHY、USB、F2FS、加密和图形依赖。对比 flame 板级 DTS 与该提交的绑定，再决定内建项与 ramdisk 模块。当前没有设备启动验证。
