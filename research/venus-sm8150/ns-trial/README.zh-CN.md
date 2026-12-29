# Pixel 4 Venus VPU5 启动实验

内部研究。基于 486a5e8 的 NS 枚举和 71e7afb 的 CVP 核心，未合入自动补丁目录，未修改旧脚本的归档校验。设备仍用 B 的延迟枚举，禁止开机自动探测。当前没有 NS 或本实验的真机结果。

## 具体差异

032712 记录显示 PAS 成功，CTRL_INIT 回读 3，CTRL_STATUS 连续 2000 次为 0。此时还没有执行 HFI SYS_INIT。寄存器回读不证明固件已读取队列。

[Coral 的 __load_fw](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L4939-L4961) 在安全 PIL 且 firmware_base 为零时执行 [__protect_cp_mem](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L4347-L4396)。移植的 firmware.c 明确排除 SM8150，资源表也未填写 cp_size。根据[原厂池定义](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/arch/arm64/boot/dts/qcom/sm8150-vidc.dtsi#L94-L131)，非像素区终点 0x01000000 + 0x24800000 正好是普通区起点 0x25800000。ACK 的 VIDEO_VAR 也是 MP 命令 0x08。此差异是否导致零响应尚待验证。

## 变量与风险

- 试验补丁仅在独立源码树上于 0010c 后应用一次。默认参数 sm8150_trial=0，保留旧启动顺序。
- 值 1 在 PAS 后分配三块缓冲，检查边界、对齐和重叠，逐页对照 DMA 分配的 SG 表与 IOMMU 翻译结果，再填写队列表。值 2 唯一额外操作是在 PAS 成功后、队列分配前调用一次原厂 VIDEO_VAR。接口失败即进入 PAS shutdown 路径，不降级重试。
- 两个实验仅限 stage 1、Pixel 4 v2、普通流 fwspec 0x602300、独占组和 DMA 域。每次模块加载最多尝试一次。不能卸载重试。保护调用可能重配安全侧映射或造成硬锁，普通流独占并不能证明安全侧兼容。先独立验证 NS 枚举和无新增 SCM 的对照，评审安全侧约束后再考虑第二档。旧 NS 脚本固定了原归档，不能直接替换模块。
- IOMMU 查询可能回退到软件页表。结果吻合也不证明 Venus 已发出总线读请求。PAS shutdown 不能证明安全侧设置已复原。不得直接转入解码阶段。

## 离线复核

ACK 3dd93d5f1d92，B 2-ram.img SHA256 为 0d0baf14481e7a494ba1c3c901c91b57c69125b5a6b47964302414d834547101。使用内嵌配置、四项板级 Kconfig 和 ns-enum/check-b.py 提取的内核导出表，clang 19，arm64，KCFLAGS=-Werror。缺完整 vmlinux，未生成新模块 BTF。

旧 CVP 原件与复编件的 .text SHA256 均为 c8b2f9fdf2b50eba46a78da95babe1edf28d3cab14aee5996e822693c3e97359。新补丁两次构建的 .text SHA256 均为 6c0ce10e6ec4b185a5526f5cb4635b466c7a27d4ea79e1778f717824b55fe960。MODPOST 通过，174 项导入 CRC 均匹配 B。

在已应用 trial.patch 的树上执行 python3 test-trial.py /path/to/drivers/media/platform/qcom/venus。测试直接提取 C 函数和探测流程片段，模拟设备树、页表、PAS、SCM 和队列分配。覆盖两段 3 MiB 加一页 SFR 的全部 1537 个单页替换、区间边界、SG 失败及 22 条探测路径。测试不访问真实硬件。
