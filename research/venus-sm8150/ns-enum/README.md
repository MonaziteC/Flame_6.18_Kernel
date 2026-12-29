# Pixel 4 SM8150 v2 · 仅枚举 Venus 普通视频流

基于 CVP 71e7afb。保持 B 的 Image、DTB、ramdisk 和 vendor，复用 032712 测试的 CVP 核心模块包。本目录替代 D 枚举，不叠加 D。仍走 TZ PAS，仅做 stage 1。已通过离线试编和静态核对，尚未在手机上运行 NS。

## 依据

032712 日志中 init=0x3、status=0，2000 次全零。主队列回读与写入一致，无法据此断定 DMA 访问成功。四个视频时钟报告 240 MHz。ACK gcc-sm8150.c 的三个 AXI 分支没有父时钟，clk_branch2_ops 没有 recalc_rate，clk.c 默认报告零。这不能证明门控关闭。vendor 里与设备校验清单匹配的 venus.mdt 有三个可重定位段，4 KiB 对齐后覆盖 0xf500000 到 0xfa00000（右端不含）。ACK 的 qcom_mdt_pas_init 已有 5 MiB PAS_MEM_SETUP 路径，不重复调用。

[原厂分类](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/arch/arm64/boot/dts/qcom/sm8150-vidc.dtsi#L94-L131)与 [v2 覆盖](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/arch/arm64/boot/dts/qcom/sm8150-v2.dtsi#L367-L383)将普通流与安全流分开。B 把四个元组放在同一设备。此实验只保留 0x2300/0x60，避免普通设备申请另外三组流，不建立安全视频会话。设备树只在本次启动的内存里变更，不操作全局 SMMU、TZ 窗口、secure context bank 或固件文件。保留原 PAS 认证。未实现原厂的全部 context bank，不能用于受保护视频。

## 离线复核

只使用原 B 镜像和 032712 的原始 CVP 归档，PowerShell 在传输前及设备端解压前核对归档散列。枚举后与启动固件前各检查一次实时 iommus、分组成员真实路径和健康状态。stage 1 还必须看到同一设备的 SYS_INIT 完成记录。

- 用 `python3 test-ns.py B.dtb` 检查流掩码和模拟 sysfs。普通范围为 2300、2320、2340、2360（十六进制），和安全侧 8 个 ID 及同控制器其他 39 个元组均不重叠。正确配置通过，8 个反例均拦截。只覆盖 DT 中直接声明的 iommus。
- 用 `python3 check-b.py 2-ram.img ./Venus-D/flame_venus_enum.ko ./venus-core.ko ./kit/flame_venus_enum.ko` 复核。B 的 18856 个内核导出中，D、CVP、NS 各自引用的 27、158、29 项版本均吻合。设置 B_EXPORTS 可在新路径输出仅含内核导出的临时 symvers，供隔离试编使用，不覆盖原文件。它不包含外部模块导出或受保护标记。
- 试编用了 ACK 3dd93d5f1d92 加四项板级 Kconfig，启用项与 B 内嵌配置一致，使用上面的临时导出表。MODPOST 通过，缺原 vmlinux，未生成模块 BTF。手工比对原 Image BTF 和新模块反汇编，pdev 到 iommu 的偏移为 16 + 840，fwspec 为 48，num_ids 和 ids 为 12、16。仍需原构建树和实机验证。未执行 Windows 脚本。
- 原厂普通 IOVA 范围 [0x25800000, 0xe0000000)。032712 的主队列、DSP 队列各 3 MiB，分别从 0xdfc00000 和 0xdf800000 开始。两段都在范围内且不重叠，SFR 地址 0xdfbff000 落在两段之间。这不能证明页表映射或固件取数成功。

## 内部实验

1. 在本目录运行 `bash build.sh /path/to/B/common /path/to/B/out`，使用最初 B 的配套源码、配置和 Module.symvers。只编译 flame_venus_enum.ko，不重编内核或 CVP。保持脚本 LF。将生成的 kit 文件夹复制为 platform-tools 下的 Venus-NS。将本目录 Test-VenusNs.ps1 和之前的 CVP venus-manual.tar.gz 放在 adb.exe 旁边。
2. 保存工作，重新两阶段 RAM 引导原 B，保持 Enforcing。不要先运行 D、其他枚举或 Venus 测试。只连接这一台设备，使用既有授权的 adb root 环境。确认桌面稳定后在 platform-tools 运行一次。

```powershell
.\adb.exe root
.\adb.exe wait-for-device
powershell -ExecutionPolicy Bypass -File .\Test-VenusNs.ps1
```

3. 脚本预检后直接枚举。模块验证 B 原节点、主板、步进和四个元组，再用同一 changeset 更新 iommus 和 status。只在 D3 成功、NS fwspec count=1 first=0x602300 ready=1、单设备分组和四个 remoteproc 正常时继续。fwspec 表示 Linux 解析结果，不是硬件寄存器回读。
4. 枚举后观察五分钟，脚本随后自动启动一次 stage 1。发现卡顿、异常重启或故障按 Ctrl+C 停止。脚本中断不能撤销已提交的内核操作。不要重试、热卸载或执行 stage 2。保留 Venus-NS-*.log。若硬锁可能只有部分实时日志。成功也应短测后重新 RAM 引导，避免持续持有电源引用。

## 判读与风险

改变流归属可能造成无匹配的访问、IOMMU fault 或硬锁。若枚举失败，先看 D0 至 D4 和 fwspec，不启动固件。握手仍全零时，只能判断单独缩小 Linux 申请的流范围不足以修复。若 CTRL_STATUS 有变化，检查 hfi_core_init、IRQ 和队列索引。必须同时出现 HFI SYS_INIT complete 和 stage 1 bound 才算通过，视频出帧仍需另测。
