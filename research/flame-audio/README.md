# Pixel 4 6.18 音频与振动实验 R10

这是 V29r8 内部研究记录。未通过整机验收，不自动加入 develop 的默认构建。没有提交用户日志、厂商配置、ACDB、固件或镜像。

## 还原内核

- ACK android17-6.18 基线为 3dd93d5f1d922d5aa97103f2322c46b724c62e17。工程以 f7f9f18523a444ef4ed05e1c8a1558a545f09ad7 的 R7 集成为起点，先完成 QSEE、drivers 补丁、SPI、graphics、phone.py、drivers.py 集成。
- 在独立工作树的工程根目录执行以下命令。应用前核对 17 份原文件，应用后核对全部 62 份文件。已有中间版本请重新准备干净基线。补丁包含检查点及 R8、R9、R10 全部内核增量，勿重复应用。

```bash
bash research/flame-audio/apply.sh phone-src
phone-src/scripts/config --file phone-out/.config -e SND_SOC_QDSP6_FLAME_RESEARCH
make -C phone-src O="$PWD/phone-out" ARCH=arm64 LLVM=1 olddefconfig Image
```

沿用 R7 的 .config、工具链和构建环境，实测 Clang/LLD 19.1.7。用 pyelftools 运行 `python3 research/flame-audio/check_abi.py phone-out ramdisk.gz`。用装有 pwsh 的主机执行 `python3 research/flame-audio/mock.py`，只连接模拟程序。

## RAM 组合

ram 下的脚本记录专项工作目录布局，依赖已有工程产物。原始 R7 的 kit、dtb、ramdisk 放在 r7 下。保留原加载器、DTB 和八个模块。将 d34c593e41e16d576c875158b5b84e81b8918afc 的 probe 与 research 复制到 r10/board，运行原有 prepare.py，使用其中已恢复振动服务声明与启动配置的 handoff9.h。未引入该提交系列的 USB 或设备树变更。

在 r10/board 中执行 bash 指向 ram/mount.sh，D 为交叉工具链 sysroot 下的 usr 绝对路径。回工作目录执行 ram/rd.py。使用原工程 smoke.sh 在 vm 下验证实际 Image 和 ramdisk.gz，记录两者的 sha256sum 与输出到 r10/logs/qemu.log。ram/pack.py 从 repo/phone-out 读取内核，核对虚拟机输入，写入 r10/test。windows 下为测试包的脚本源码。测试仅适用于 flame、槽位 b、已配套 vendor_618_v29r5 的测试环境。临时 adb root 需在可信主机明确同意，结束核对 UID 恢复。

## 证据与限制

R9 Fix1 真机已注册声卡。16 位模式在步骤 2 读取 mixer_paths 时返回 ENOENT，尚未发送 DSP 事务。R10 改用调用进程的文件系统视图读取五份固定资产，保留长度、摘要和功放保护检查。R10 真机已通过五份文件检查。测试为静音配置，未启用真实媒体数据、DMA、RUN 或功放解除静音。

R10 本地通过 ARM64 编译、420 个模块符号版本检查、13 个模拟 ADB 场景、QEMU 启动流程及 RAM 包校验。仍有 flamelog 签名与四个内建驱动重复注册警告。安全服务、图形栈和桌面尚未完成整体验收。

| 本地构建 | SHA-256 |
| --- | --- |
| Image | ae6f75958006a4684b9e6aaa2286f697247968843e8d7e8bb4f8015476d57e4b |
| ramdisk.gz | a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1 |
| 2-ram.img | ab0bac7b9a2b8a0f135fbc34df219b90f1c49cd925c17b48f5d70e480c2e20d4 |

## 2026-12-28 R10 真机回测

Pixel 4 flame，槽位 b，6.18.39-4k-g3dd93d5f1d92-dirty，SELinux Enforcing，系统启动完成。用户确认振动正常。vendor.vibrator.cs40l25 正在运行，IVibrator/default 已注册。后续回归保留原厂振动服务声明与启动配置。这次未覆盖所有波形或长时间稳定性。

声卡 0、MM1、MM2、MM5 可见。16 位 MM5 在步骤 13 CORE 全局拓扑返回 EINVAL，flags=0，冻结标记为 1。未取得成功 ACK，未执行 24 位测试。现有记录无法区分本地验证失败、APR 发送失败或 DSP 返回非零状态。下一步分别记录三个环节的返回值，保留失败即停和功放保护。测试结束 ADB 已恢复到 UID 2000。
