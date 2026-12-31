# Flame Venus 独立非安全硬解候选：DT + 一次性迟枚举门禁

状态：离线 DT / stage gate ABI 已核验，未运行任何手机操作。不是 R7/R8 更新包，也不是实际硬解证据。

## 首选路径：独立实验内核、direct DT、direct gate

1. 从 R7 稳定 ACK6.18 的独立 checkout、独立 out、独立 kernel release 开始。
   保持 R7/R8 的镜像和 vendor 不变。合并经过审核的 SM8150 Venus 驱动候选，仅用于独立实验。
2. 合并 `experimental.config`，运行 olddefconfig，确认 `CONFIG_VIDEO_QCOM_VENUS=m`。
   原 ACK `drivers/media/platform/qcom/venus/Kconfig` 已有 `select OF_DYNAMIC if ARCH_QCOM`；
   因此新实验内核自动具有 `CONFIG_OF_DYNAMIC=y`，不需要启用 `OF_OVERLAY`、全局修改 SMMU 或保留内存。
   核对配置差异、内核版本、实际 Module.symvers 和全量原模块 ABI。
3. 使用 `direct.candidate.dtb`，保留 /soc@0/video-codec@aa00000 = disabled。
   这是对实际 R7 DTB 的离线 additive merge，不是 Linux runtime overlay！
   初次实验启动不应枚举 Venus、更不加载 Venus 模块。保留所有其他 DT 属性原始字节。
4. 从对应实验 kernel 的真实完整 out 中重编 gate（`DIRECT=1`）和 Venus core / decoder。
   不拷贝这里的 R7 stage ABI 参考 KO，不混旧 Module.symvers、不签名强装、不强制加载、不加载 encoder。
   编译输出应包含 BTF 与 BTF.base、实际 kernel release/vermagic、每个符号 CRC 对应实验内核。
   禁止将 gate / Venus 模块加入 init rc、modules.load 或自动 modprobe。
5. 待明确实机试验授权之后，实验 RAM 启动正常进桌面、至少五分钟稳定、已有音频和 SSC 证据通过。
   记录 dmesg -w 到主机；先运行只读 gate_preflight.sh before。
   之后必须由明确操作单次装载匹配的 direct gate 模块 enumerate=1（本文不执行）；
   观察 GREADY 和后续 read-only gate_preflight.sh after，再观测四 remoteprocs 和 SSC 音频。
   GREADY 只能说明正常 OF 迟枚举、设备级 IOMMU 资料和约束吻合，并非实际地址映射、PAS 或 HFI 成功。
   GFAIL_STOP / 无 GREADY / 冻结重启 时，不能加载 Venus core；仅 RAM 回到实验或稳定镜像，
   不热移除、不重复枚举、不改 SELinux、不改 persist。
6. 只有前一阶段放行，才考虑单次 Venus core 装载的显式 Flame NS gate 和准确的 HFI queue ABI 参数。
   驱动须验证所有 DMA 地址实际落在 [0x25800000,0xe0000000)，原生 PAS 认证成功、标准 CP
   qcom_scm_mem_protect_video_var 成功，且 CTRL_STATUS、SYS_INIT_DONE 独立取证。
   驱动资源必须使用 cp_start=0, cp_size=0x25800000, cp_nonpixel_start=0x01000000,
   cp_nonpixel_size=0x24800000；失败停止，不跳过 TZ 成功条件。
   禁 secure decoder/encoder；不启用 CVP domain 独立队列或 CDSP 额外映射。
   初始纯普通解码 CTRL_INIT=1；DSP Q-table/UCREGION 仍按 stock 非 CVP 指向 HOST queue，
   无独立 DSP 共享分配。V4L2 出帧之后才 Android Codec2。

## DT 静态验证

- R7 原始 DTB SHA256:
  7aa5cee0b12b462ae85f3a7405096b428fc087c96f7650fabfe949a99c93f05d
- direct: 385d97e70b1569cae9af9eb215e7f7012760fb0850f6ceeca0949771ac90139b
- staged: 4fb8202c3da833ab0af76cd68f82dc2ad9be51aa23f485e43cdcc9bc6357b3c1
- 两者均保持每个原节点全部原属性 byte-exact，仅为原 firmware/VideoCC/turbo OPP 三个未分配 phandle 的节点新增
  phandle。保留 FDT reserve map、所有既有物理内存、本机四 DSP、时钟、SMMU、音频和 SSC 配置。
- direct 新增 11 节点，staged 新增 12 节点；没有 encoder、secure decoder、video-firmware 子节点。
- 注册唯一 SM8150 v2 非安全 stream: SID 0x2300, mask 0x60；解析实际 R7 所有已有相同 IOMMU
  provider 的 spec，掩码匹配的 SID 集合不存在重叠。
- 地址空间预留 low=0+0x25800000, high=0xe0000000+0x20000000；两节点无 reg，故不是物理内存映射。
  物理 signed MDT 保留区首个 memory-region 仍 0x99000000+0x500000 no-map。
- 依据 Qualcomm stock Google coral SM8150v2 DT 和实际 Raphael 实测资源名：
  7 clocks + 4 resets，Venus/VCODEC0/CVP hardware power domains，加 MMCX 唯一 OPP pmdomain；
  200 MHz/min_svs, 240/low_svs, 338/svs, 365/svs_l1, 444/nom, 533/turbo。
  CVP clocks/domain 为 shared firmware dependencies，不表示开启 CVP DSP queue mode。
- 两个 ICC path 为 MASTER_VIDEO_P0->SLAVE_EBI_CH0 (video-mem)，MASTER_AMPSS_M0->SLAVE_VENUS_CFG (cpu-cfg)。
- R7 vendor 固件哈希清单 `venus-firmware.sha256`：signed ELF32 ARM venus.mdt，
  paddr range [0x0f500000,0x0f9ff020)，按页取整正好 5 MiB；不修改固件。
- `test_offline.py` 11 direct + 13 staged 负向变更全部拒绝。
  孤立 overlay 编译时因为引用真实 base phandle、父 interrupt-parent 在 base，dtc 会报告 overlay-only 解析警告；
  合并后完整 DTB 反编不新增 Venus 相关资源警告。

## R7 stage gate：仅备选和 ABI 证明，非推荐实验路径

R7 本身 CONFIG_VIDEO_QCOM_VENUS unset，OF_DYNAMIC/OF_OVERLAY unset，
Module.symvers 无 of_changeset_*；不能直接拿历史 D 模块。
`staged.candidate.dtb` 将唯一可用 child 置于 disabled simple-bus staging parent；
parent 的 #address-cells/#size-cells=2，ranges/dma-ranges 为空 identity，通过实际 SoC bus 64GiB identity。
ACK of_platform_bus_create -> of_platform_device_create_pdata 会先拒绝 disabled parent，
所以不递归 child；fw_devlink_parse_fwtree 仅递归 available child。
stage gate 使用正常导出的 of_platform_device_create，实际 Linux device parent 明确为已枚举 soc；
创建后检查实际 parent / name / driver、真实 ARM SMMU fwspec 单唯一 packed 0x00602300、
专属 group、严格 DMA domain、force_aperture、[0x25800000,0xdfffffff] 完整 aperture、
IOMMU provider 上报精确 low/high IOMMU_RESV_RESERVED。以上仍必须由真机 GREADY 确认。
它不修改 OF 属性、不涉及 MMIO/PAS/固件，但平台枚举本身可能设置 SMMU。
此备选仅适用于匹配阶段和特意审查过的 staging node；实验完整内核既然会有 OF_DYNAMIC，
优先用 direct 路径（D 实机验证过），无须引入 staging 布局。

## 可复现离线构建（不运行手机）

    python3 dt_candidate.py "$R7_DTB" direct --emit direct.dts
    "$ACK_OUT/scripts/dtc/dtc" -I dts -O dtb -o direct.overlay.dtbo direct.dts
    "$ACK_OUT/scripts/dtc/fdtoverlay" -i "$R7_DTB" -o direct.candidate.dtb direct.overlay.dtbo
    python3 dt_candidate.py "$R7_DTB" direct --verify direct.candidate.dtb

    make -C "$EXPERIMENT_ACK" O="$EXPERIMENT_OUT" ARCH=arm64 LLVM=1 \
      M="$ISOLATED_GATE_SOURCE" DIRECT=1 modules
    python3 abi_check.py "$EXPERIMENT_OUT" "$ISOLATED_GATE_SOURCE/flame_venus_gate.ko"

R7 stage 参考编译使用 Debian LLVM 19.1.7 与配套 pahole 1.30；
真实 R7 ABI 初次 36 CRC、增强资源与 fwspec 门禁后 37 CRC，BTF/BTF.base 成功，
无模块依赖。当前最终参考 KO SHA256:
2ef96f03e8cd040e3e63a126e6056024417fcd5d57325bb4fc7db60b54f7ea57
（不使用它在实验新内核，也不装到稳定 R7/R8。）
