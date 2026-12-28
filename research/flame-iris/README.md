# Pixel 4 SM8150 v2 实验性硬件视频解码

本目录是独立的 ACK 6.18 研究补丁。没有加入默认构建，没有注册 SM8150 设备或运行真实 VPU。未修改音频、供电、AOD、SMMU 或安全策略。不要直接在稳定版启用设备。先前的风险记录见 [Venus 隔离审计](../graphics/venus-sm8150-audit.md)。

## 已实现的部分

- 在 Gen1 解码参数设置阶段增加可选的固件缓冲区查询。使用独立 completion，并检查会话、格式、长度、计数、对齐和容量。先验证整份结果，再更新内部缓冲区。已有缓冲区不能直接扩大。实验上限为每类 32 个、每个 128 MiB、合计 512 MiB，属于本次保守限制，尚未验证真实固件的响应集合。未给现有平台打开 query_gen1_requirements。
- 将启动、通知、中断、看门狗和休眠寄存器操作从共用路径分离，保留现有平台默认实现。新增 iris_sm8150_regs，按原厂 VPU5 的非 CVP 路径设置两套队列寄存器。中断先读取状态，再依次写 0xd201c 和 0xe0014。没有把这套寄存器接到其他平台。
- 原厂 sm8150-vidc.dtsi 的 0x1300 在 sm8150-v2.dtsi 被覆盖为 0x2300，掩码 0x60。原厂非安全地址窗口从 0x25800000 开始，长度 0xba800000。当前只检查启动队列与 SFR 地址，不能代替完整 DMA 分配约束。禁止通过关闭隔离来测试。

## 本地证据

在独立干净的 ACK 3dd93d5f1d922d5aa97103f2322c46b724c62e17 上使用 Clang 19 编译 Iris ARM64 子目录，KCFLAGS=-Werror 通过。没有编译整机镜像。主机 ASan/UBSan 和静态 AArch64 QEMU 用户态运行两项测试均通过。覆盖分离与普通输出、212 种截断长度、12 种无效响应、32 种中断状态、6 组越界或重叠地址、启动错误和超时。模拟寄存器只证明代码行为。没有测量帧率、功耗或硬件稳定性。

本机配套 vendor_618_v29r5 和 R7 DTB 离线核对显示，venus.mdt 的 5 个分片长度匹配，3 个可装载段页对齐跨度等于预留的 5 MiB。未验证签名或启动。32/64 位 libqcodec2.so 均包含 /dev/video32、/dev/video33 和 msm_vidc 元数据字符串。Iris 使用动态节点，尚须跟踪实际的 open、格式协商、私有控制和缓冲区导入。XML 声明无法证明硬解。

## 复现

在隔离的 ACK 工作树和单独的输出目录执行，D 是本目录绝对路径，ACK 是上述干净内核源码，OUT 是新目录，CONFIG 是已有 Flame 内核配置。需要 LLVM、Python 3、C 编译器。检查本地 vendor 需要 debugfs、fdtget。

```bash
git -C "$ACK" apply --check "$D/iris-sm8150.patch"
git -C "$ACK" apply "$D/iris-sm8150.patch"
mkdir -p "$OUT"
cp "$CONFIG" "$OUT/.config"
"$ACK/scripts/config" --file "$OUT/.config" -e VIDEO_QCOM_IRIS -d VIDEO_QCOM_VENUS
make -C "$ACK" O="$OUT" ARCH=arm64 LLVM=1 olddefconfig
make -C "$ACK" O="$OUT" ARCH=arm64 LLVM=1 KCFLAGS=-Werror -j8 drivers/media/platform/qcom/iris/
for test in test.py test_regs.py; do
  ASAN_OPTIONS=detect_leaks=0 python3 "$D/$test" "$ACK"
  CC='aarch64-linux-gnu-gcc -static' RUNNER=qemu-aarch64 python3 "$D/$test" "$ACK"
done
python3 "$D/check_vendor.py" "$VENDOR_IMG" "$FLAME_DTB"
```

## 接下来的验证

先完成标准 IOMMU 地址窗口、PM 域与时钟复位、OPP、固件 PAS、仅解码的平台描述以及固件返回的内部缓冲区类型核对。当前不具备绑定这些资源的条件。保留默认隔离与签名校验。随后在独立的已授权实验机上验证 H.264 解码的真实 NV12 帧、重复关闭与重开，最后再验证 Android Codec2 实际使用的硬件节点和帧输出。

## 对照来源

- [Google Coral 4.14 驱动](https://android.googlesource.com/kernel/msm/+/refs/heads/android-msm-coral-4.14-android13/drivers/media/platform/msm/vidc/) 中的 venus_hfi.c、vidc_hfi_io.h，以及[同一分支的设备树](https://android.googlesource.com/kernel/msm/+/refs/heads/android-msm-coral-4.14-android13/arch/arm64/boot/dts/qcom/)。
- [Iris 1 提案与后续评审](https://lore.landau.one/lkml/4oikpiwwg6mmma7egfbhjq42zwjblywhlxea2qlzpqxolf4gxc@lfevq77pxgsy/T/) 和 [Linux Iris Gen1](https://github.com/torvalds/linux/tree/master/drivers/media/platform/qcom/iris) 的查询协议与类型映射。没有照搬 SC8180X 设备树。
