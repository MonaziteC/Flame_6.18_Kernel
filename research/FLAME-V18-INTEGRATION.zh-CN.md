# Flame V18 集成记录

接续 [cfcf1c5 交接](FLAME-V18-HANDOFF.zh-CN.md)。合并后统一在 develop 开发。默认使用早期 CDC，随后向 Android 交还 USB，由已授权 ADB 获取日志。尚未验收真实 HOME。

原 develop 的持续 CDC 方案与默认方案互斥。要复现原版，在完整克隆中运行 `git worktree add --detach ../flame-cdc 1c52f07d821fbf0e4460086747ba546dadc3116a`。这会取出当时配套的内核模块、打包脚本和采集程序，不创建分支。

## 已构建的内容

- [内核 50328030598](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/50328030598) 使用 7c68cc8，将线性 ABGR8888 补丁实际编入 ACK 6.18.39 的 ARM64 Image，保留 simpledrm 和 MSM DRM。编译日志有两个目标对象，缓存已保存。
- [组包 50328186604](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/50328186604) 使用 5f4903b。核对补丁哈希、实际 SPI DT 和模块，12 项 USB 宿主测试通过。ARM64 合成分区测试通过 PID1 交接、cgroup、DM 名称、固件规则正反例和磁盘哈希。解压 2-ram.img 所含的 Image 为 46762496 字节，与新内核逐字节一致。引导器与 V17 相同。
- Image SHA-256 `5c8a64692f3a73a395f0b9c42f3f012c87a2eeac8b50ed695fb3e6b59dee3a7c`
- 工程 ZIP SHA-256 `73316b590eb4c9408a26cf22799254641bec5074e5bcebe6b77586442eb9dca0`
- [develop CDC 回环 50326282546](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/50326282546) 在独立 QEMU dummy_hcd 上收到交接后的标记，未混入上述工程包。工程包先释放 CDC，依赖已授权的同次启动 Android USB 才能取得后续实时状态。两条路径均无新的真机结果。

## 安全服务和内存

[Floral fstab](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/938cd7d973142fa13514e3b763a2c1bb7267bbfd/init/fstab.hardware) 中的 /vendor/firmware_mnt 对应按槽选择的只读 modem VFAT。旧临时挂载表丢弃这条规则。当前只保留精确匹配的原厂条目，不接受 rw、额外参数和 userdata。保留条目不能证明 mount_all 实际成功，也不启动基带。Flame vendor 8f1ff4f6 的 AArch64 qseecomd 依赖 libQSEEComAPI，libdrmfs 导入 listener 接口，libkeymasterdeviceutils 引用 /vendor/firmware_mnt/image。不能由静态引用推断具体一次失败的根因。

[B2 Floral 专用内存配置](https://android.googlesource.com/kernel/msm/+/6ef255005ceaae118d35fba8585de7ba1d4d5efb/arch/arm64/boot/dts/google/sm8150-floral-memory.dtsi) 覆盖通用 SM8150 的配置。继续保留现有板级保留区，不启用未验证的共享内存桥。

[ARM64 DMA-BUF 测试 50329111131](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/50329111131) 使用独立的旧 6.18 基线 50223002421，真实 system heap，4 KiB 页，跨页 20 字节，校验两页全部字节与失败后重复映射。仅处理普通 RAM 的 CPU 访问，无物理地址推导、SCM 调用、secure ownership 转移或设备注册。测试模块不进入手机包。Android listener、QTEE、TEE 和 StrongBox 仍需适配与真机验证。

## 用户态

[产品入口](graphics/android17-split/flame-product/README.md) 修复两个错误的 AOSP 版本要求。实际 PixelOS manifest 通过 snippets 替换了 hardware/interfaces 和 frameworks/native。git-repo 16f1a021 解析得到八项目唯一版本，故意改错 hardware/interfaces 后拒绝继续。完整源码需要普通 Linux 构建机，当前工作区 AF_UNIX 被拒绝且可用空间约 17 GiB。因此尚无 m nothing、完整 Composer、Mapper5、allocator、Mesa、签名、VINTF、真机帧和 HOME 通过记录。请勿把工程 ZIP 当作桌面版本。
