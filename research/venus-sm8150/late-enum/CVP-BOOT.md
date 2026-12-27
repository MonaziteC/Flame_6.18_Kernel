# Pixel 4 · Venus 5.2 启动命令与 DSP 队列

直接基于 G 的 eba9452，包含超时采样，不叠加 H。目标是一次 stage 1 测试区分启动无响应、HFI 消息超时和初始化完成。没有启用开机加载。

## 为什么修改

Google android-msm-coral-4.14-android13 的 [SM8150 平台表](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/msm_vidc_platform.c#L359-L433) 将 domain-cvp 置 1，[资源解析](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/msm_vidc_res_parse.c#L825-L826) 读取该值。[VPU5 队列地址](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L4685-L4701) 与 [启动命令](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L1265-L1276) 同受此值控制。G 给 DSP 配独立队列却只发送 BIT(0)。本次只对 SM8150 使用 BIT(0) | BIT(1)，同步[原厂 DSP 调试队列](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L1738-L1758)的 rx_req=0。保持单次启动和现有超时。

[原厂分配](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L1674-L1715)涉及 CDSP 内存，[发送给 DSP](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L2193-L2228)发生于提交 SYS_INIT 之后。这里沿用 G 的 Venus DMA 分配，不向 CDSP 导出队列，不提供完整 CVP 服务。保留现有 PAS、VIDEOCC、IOMMU 和内存保护策略，不调用额外 SCM。仍存在固件不响应、IOMMU fault、MMIO 异常及整机卡死风险。未编译或实测。

## Dot 操作

1. 在 G 的独立副本只追加 patches/drivers/0010c-media-venus-sm8150-cvp-boot.patch。若从固定 ACK 构建，按 scripts/build.sh 应用本分支补丁一次。不能混入 H。用原 B 配套配置、符号和工具链增量编译 venus-core.ko，完成 modpost，用 scripts/pack-venus.sh 更新模块包。
2. 将 venus-manual.tar.gz、本目录 stage1.sh（LF）及 Test-VenusCvp.ps1 放在 platform-tools。用原 B 两阶段 RAM 包重新引导，保持 Enforcing，不刷分区。依 [README](README.md) 完成 D 枚举并观察系统稳定，确认四个 remoteproc 正常、没有新故障。仅连接这一台设备，使用现有授权的 adb root 环境。
3. 以下命令会直接运行一次 stage 1。它先启动持续日志，校验包和设备，再加载核心。不要先运行其他 stage 1，不热卸载、不重试、不运行 stage 2。

```powershell
.\Test-VenusCvp.ps1
```

4. 保留同一时间戳的 Venus-CVP-*.log。若设备失联，保留 live 和终端输出。短测后重新 RAM 引导，成功时模块会持有电源引用。

## 判读

- 先找 SM8150 CVP: CTRL_INIT=0x3。该行只表示准备写入。F、G 日志前缀保留。
- CTRL_STATUS 一直为零时采集 diag0 至 diag4，依次为缓存 IRQ、wrapper、控制寄存器、主队列映射和框架时钟。命令可能自清，读回地址不证明固件能取数，单次 WFI 不证明 CPU 停机。查看 PAS shutdown。
- 握手通过后关注 hfi_core_init 返回值与 cmd、msg 的读写位置。它们是瞬时样本，不能单独证明中断丢失。若返回超时，结合 IRQ 和队列是否消费判断下一步。
- HFI SYS_INIT complete 和 stage 1 bound 均出现才算第一阶段通过。不能据此宣称硬解码成功。
