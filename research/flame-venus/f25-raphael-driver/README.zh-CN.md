# Flame SM8150 Venus H.264 非安全解码研究候选（冻结 build7）

**未上机、未发试验包、不属于 R8 日用基线。** 这是针对 Pixel 4（flame）主线内核的独立源代码补丁。真实 6.18 构建和主机测试通过不代表 Pixel 固件已经握手、已经解码或 Android Codec2 已经可用。IRIS1 是 SM8150 的 VPU 硬件代号；本候选是 **Venus 驱动**，不启用 Linux Iris 驱动。

## 基线与来源

- 目标源：ACK `3dd93d5f1d922d5aa97103f2322c46b724c62e17`，实际 R7 kernel release `6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7`。
- 参考：[Aospa-raphael-unofficial/linux venus d6e388a](https://github.com/Aospa-raphael-unofficial/linux/tree/d6e388a72148001b0e32de6e25fab1d3f292fece)。真实 [VP8 30 帧、13,824,000 字节 NV12 与软件逐字节一致](https://github.com/Aospa-raphael-unofficial/linux/commit/826f5a958a331c3b39983eb6ad73fceb64f722a4)，[第一帧及修复 OF parent ref](https://github.com/Aospa-raphael-unofficial/linux/commit/619da209677c4edcf63eb375620c9da3ba8a6f5b)。这些证据来自 Raphael (SM8150)，不是 Pixel 4 实机。
- Pixel 原厂：[Google kernel_msm Coral 6ef25500](https://github.com/aosp-mirror/kernel_msm/tree/6ef255005ceaae118d35fba8585de7ba1d4d5efb) 的 sm8150-v2/vidc DTS、venus_hfi.h/c、vidc_hfi.h/hfi_response_handler.c 提供真正的资源、HFI4 buffer要求和队列格式。
- 原项目 [NS transport 0a65d75](https://github.com/MonaziteC/Flame_6.18_Kernel/commit/0a65d7540d1647fd0a85ab4d30600e7d389676e0)、[NS fault 119beead](https://github.com/MonaziteC/Flame_6.18_Kernel/commit/119beeadf584756c87182fb0fe6e99932c864f59) 的有界轮询、ring transport 和 decoder buffer parser 经 HFI4 适配。
- 参考的 SM8150 VideoCC 源码/绑定头与实际 ACK 完全相同 Git blob `3024f6fc89c8b374f2ef13debc283998cb136f6b` / `c557b78dc572f57fa0fad364484d25a355123886`。本补丁没有任何 VideoCC、SMMU、SCM、DSP/音频、SELinux 或系统分区修改。
- 原厂签名 Flame `venus.mdt`（b02 自报 `VIDEO.IR.1.2-00053-PROD-1`），原 0x99000000/5 MiB no-map carveout，不能换用 Redmi 或三星签名固件。

`UPSTREAM-COMMITS.tsv` 记录每项精确上游提交和取舍。保留 HFI4/IRIS1 非安全解码所需代码；明确排除新安全 SMMU 域及 encoder PERSIST，Makefile 仅编 venus-core/venus-dec。venc.c 的唯一签名调整是与改变后的公共 buffer callback 类型保持源码一致，不是编码实现，也不会编入候选。许可证沿用原内核 GPL-2.0，见 COPYING 与 GPL-2.0.txt。

## 第一轮受控变量

只有人工确认并通过独立设备枚举门禁后，才能加载该实验模块。两个参数都必须显式选择；默认拒绝绑定：

- `flame_sm8150_decode=1 flame_sm8150_qtbl=456`：首选：Pixel stock AArch64 288 字节表头 + 168 字节队列描述。采用 stock setup_dsp_uc_memmap_vpu5 的 no-CVP CPU 镜像 fallback；**不是原厂完整 domain_cvp=1**。device_addr 保持 0（不泄漏 kernel pointer）。
- `flame_sm8150_decode=1 flame_sm8150_qtbl=192`：Raphael 24 字节表头 + 168 字节队列描述。仅在独立新 RAM boot 时作为对照。两者除表头/队列起点外相同；均 HFI4、DSP mirror、CTRL_INIT bit0，不开启 CVP。

完整原厂 CVP 需要 CDSP 专用设备分配、独立 DSP 映射，以及真实 DSP RPC 交付，旧试验将普通 Venus DMA 冒充 CDSP 并发送 bit1 不构成等价验证。本候选不实现。标准 TZ/PAS auth→VIDEO_VAR protection→队列分配/映射审计→SCM remote-state resume→CTRL_INIT→真 SYS_INIT_DONE 单次有界验证，SCM 返回错误不吞。Pixel 原厂冷启并无单独 remote-state resume，但 Raphael 有这一步；若真实日志在该处返回 -EINVAL，后续以原厂冷启为**独立单变量**，不应预先放行。所有 IOVA 只允许普通 `0x2300/0x60` context，验证实际 fwspec 0x00602300、组独占、强制 DMA aperture 和下/上保留区，监测真实 SG→IOVA 逐页映射，不改全局 SMMU 或跳签名。

手工研究测试仅一个 CAP_SYS_ADMIN 会话、标准 V4L2 MMAP、H.264。禁止 Android C2 未授权抢占、DMA-BUF import/export、USERPTR、DRC、自动加载、热解绑/卸载和实验期间休眠（system suspend 明确 -EBUSY，保存 PM + module ref）。设备状态只读 `flame_status` 为 `HFI_READY_UNVERIFIED_FRAME profile=...` 也只表示控制路径通过，尚不是真正解码。FAILED_* 或 STARTING 不准继续。每次仅测试一个 profile；新 RAM boot 是唯一恢复方法。成功门槛：正确 H264 node、真实 DQBUF 帧内容校验、完整 EOS、退出后安全终止，日志无 fault/hang；**不以枚举/能力声明/MediaCodecList 作为硬解成功**。

当前 H264 mask 明确限制为 H264；VP8/VP9/MPEG2 legacy extradata 路径不可能在该配置到达。将来开放这些 codec 前，必须另行修复 CAPTURE extradata 的 lifetime（STREAMOFF/REQBUFS(0) 不能早释放，只有 END/ABORT/PAS 确认后才能回收），再实机验证。不要将其作为本次扩大 codec 的依据。

## 离线验证

1. `patch --dry-run -p1` 对未修改 ACK Venus 源全 18 文件成功，无 fuzz/拒绝（dry-run.log）。
2. `git diff --check` 成功；每个源文件见 SOURCE-SHA256SUMS。
3. Clang19，ARM64，`KCFLAGS=-Werror`：core 与 decoder 编译、modpost、BTF 均成功（build7-final-btf.log。早先 build4 缺 resolve_btfids 已纠正）。实际 R7 参考 `.config` SHA d15da3593497ce256701b2a757a79f997d28f329158ac25f5331c3c52e1d407c，Module.symvers SHA aaf018a2d89a9d859ab97e4d4726246563cfe59aaceaea39a439f08b4ec76b36，vmlinux SHA 691294fced15074eb781c7d6662f9619ae8de19eafac5c7ce31162148d4887c7。复制构建生成头/符号到独立 out，仅只读引用精确 R7 vmlinux BTF。
4. `check-abi.py` 真实 ELF AArch64 + exact vermagic + basic modversions CRC，core 178、decoder 129，全匹配；两文件均含 .BTF/.BTF.base（abi-offline.json）。
5. `test-transport.py` 提取实际 C 函数以 ASan/UBSan 主机编译和确定性 MMIO mock：192/456 表头、ring wrap/wakeup/坏指针/截短、CTRL_INIT 仅真 ready、error/watchdog/timeout、Coral codec mask/12-entry HFI4 buffer requirement（保留 count_min/min_host 顺序、忽略 RECON type9）通过（transport-test.log）。这不是运行真实固件，也不验证电源、SMMU硬件、媒体帧、VB2真 ioctl或 Android C2。

**部署禁令**：离线 R7 .config 的 VIDEO_QCOM_VENUS 为 unset，只是通过 Kbuild override 构建这两个对象；新的实验 kernel 启用 `CONFIG_VIDEO_QCOM_VENUS=m` 后会自动 select OF_DYNAMIC，必须从新的完整 out 重新编译 Image/模块、核对生成 DTB/符号/签名/BTF，不可直接 insmod 此处离线 .ko。此 handoff 无固件、无二进制。

## 何时恢复真正的 Android 编解码器

主线 H264 V4L2 M2M 首帧通过后，仍需独立 vendor Codec2 V4L2 bridge/适配原厂私有 MSM VIDC UAPI，并实测标准 Android MediaCodec decode/encode/EOS/seek/drain/实际输出；不可伪造 profile、level、硬件 flag 或尺寸。普通编码的 IRIS1 PERSIST 仍需独立 secure CP_NON_PIXEL SID 0x2304/60、真实 SCM VMID page-table 与 payload 保护/回收生命周期（Raphael fa596a69、f10c0e0），需另外安全审校；不存在用普通 NS DMA 替代该保护的合理捷径。原厂 protected streams 不能据此启用。不要将暂时禁用原厂 codec 的 XML 行为作为最终修复。

## 复现离线编译（工程端，不是上机指令）

将补丁在独立的准确 ACK 源目录 `patch -p1` 应用，保留 stable R7 原源。把 patched Venus 源复制到独立 external module dir；使用匹配 R7 的 generated include/arch/arm64/include、scripts、.config、Module.symvers、tools/bpf/resolve_btfids（只复制到新的独立 out），只读提供精确同次 vmlinux 给 BTF。用实际原工具链：
```sh
make -C "$ACK" O="$ISOLATED_OUT" M="$ISOLATED_VENUS" ARCH=arm64 LLVM=1 CONFIG_VIDEO_QCOM_VENUS=m KCFLAGS=-Werror modules
python3 check-abi.py "$ISOLATED_OUT" "$ISOLATED_VENUS"
python3 test-transport.py "$ISOLATED_VENUS" "$TEST_OUTPUT"
```
对于真正实验版本，改为新完整构建 out 与该内核实际 Module.symvers，且独立 DT/枚举和一键核对样本必须重新校验。不要把此研究源合入 R7/R8 稳定镜像，不自动加载、不刷写。
