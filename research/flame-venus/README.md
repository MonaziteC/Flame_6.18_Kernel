# Pixel 4（flame）Venus 5.2 实验

仅开发用。V29r6/r7 进桌面卡死的根因尚未确定。此目录不被日用构建引用，venus.dtsi 默认 disabled，不提供刷机镜像。实验只针对 SM8150 v2 普通解码。旧 R7 的设备树与本补丁不兼容。

## 实现与约束

- 在 ACK 3dd93d5f1d922d5aa97103f2322c46b724c62e17 的 Venus 内增补 SM8150 资源。参考 Google coral Android 13 的 sm8150-v2.dtsi、sm8150-vidc.dtsi、venus_hfi.c，以及本仓库 8334fff 的实验。4 路复位、MX/MMCX 两个性能域，核心时钟使用 OPP。带宽表沿用 SM8250，性能档投票和实际供电顺序仍待核验。
- 用静态 decoder 子节点。直接在 Kconfig 启用 Venus 后动态 OF 依赖与当前内核导出表不匹配。保留原配置，通过外部模块 Kbuild 编译。Kbuild 同时构建 encoder，但设备树不注册 encoder。
- 使用设备级 iommu-addresses 预留低端和高端 IOVA，保留非安全窗口 [0x25800000, 0xe0000000)。仅声明 0x2300/0x60。检查 DMA 域、保留区、队列分配和固件内存。未修改全局 SMMU，也未验证实际流路由。预留区描述检查不能证明所有运行时映射正确。
- 只走 venus.mdt、5 MiB 预留内存及标准 PAS 认证，保留错误码。修正 VPU5 软中断、启动状态、共享队列长度、AXI halt 与恢复。保留 ACK 的 HFI 6xx 能力框架和旧寄存器布局，单独解析 v5 缓冲区需求。过滤等待窗口外的释放回包，尚不能识别等待期间到达的旧请求回包。

## 离线复核

使用匹配的 arm64 ACK 源码和已准备好的独立内核输出目录。输出目录需使用对应内核的 Module.symvers。本次使用 R11 本地 phone-out 的 vmlinux.symvers 复制到实验输出目录作为 Module.symvers。需要 LLVM、patch、Python 3、pyelftools 和主机 C 编译器。

```sh
bash build.sh "$ACK" "$OUT" "$NEW_WORKDIR"
```

- 干净重放补丁并以 -Werror 编译。6.18.39-4k-g3dd93d5f1d92-dirty 的 core、dec、enc 分别核对 157、121、94 条版本记录，包含模块间引用。独立目录没有 vmlinux，跳过 BTF。此检查不覆盖签名、手机实际模块加载或运行时 ABI。
- test.py 提取实际 C 函数，在主机 ASan/UBSan（关闭泄漏检测）及 QEMU AArch64 上通过。模拟固件错误传播和回滚、启动超时与错误位、中断掩码、405 种报文长度及畸形条目。模拟未运行真实固件。
- 将片段追加到本地 Flame DTS 副本，预处理和 dtc 通过，警告与未追加时相同。实际设备尚未验证。
- 下一步先核实设备首次绑定时的 IOVA 预留、域归属、时钟与复位，确认不会影响桌面。再验证 PAS、SYS_INIT、关闭重开，最后用普通 H.264 单流核对实际输出帧、像素内容与 EOS。未完成这些测试前保持禁用。
