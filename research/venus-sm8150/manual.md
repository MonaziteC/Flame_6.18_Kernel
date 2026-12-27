# Flame v29r8 · Venus 5.2 手动验证

仅用于 Pixel 4 SM8150 v2.0、ACK 3dd93d5f1d922d5aa97103f2322c46b724c62e17 和 vendor_618_v29r5。此分支基于 eda2fbeb48e0b25a10488ad10010caa8db62f167，没有启用 apps_smmu skip-init，也没有改变 remoteproc。不要将实验模块放入 modules.load 或 init。整个实验沿用两段 RAM 引导，不写分区。

## 构建与取证

按原流程运行 scripts/build.sh。已有独立构建目录时，在仓库根目录运行 `bash scripts/pack-venus.sh /path/to/out artifacts`。脚本读取 ACK 的 modules.order 和各模块 .modinfo，按依赖顺序生成 artifacts/venus-manual.tar.gz。使用同一次构建的 Image、DTB 和模块，勿混用不同构建。解压到设备上的临时测试目录。需要系统已有的模块加载权限，保持 Enforcing。若模块签名、SELinux 或 modules_disabled 阻止加载，记录错误并停止。

另开终端持续保存内核日志（有权限时使用 `adb shell dmesg -w`），每次记录启动时间和模块命令。先确认桌面、ADB、四个 remoteproc 和原有外设健康，检查 /sys/fs/pstore。冷启动仍会枚举 DT 设备并建立 IOMMU 分组，因此首先对比完全不加载模块的启动。任何卡死、IOMMU fault 或远端处理器异常都应停止后续阶段。不要在异常后重复 insmod 或在线解绑。

## 每一档单独 RAM 启动

在解压目录用设备上有权限的 shell 执行。

1. `sh venus-manual.sh check` 只检查版本、固件 SHA-256、模块和 remoteproc，不加载驱动。
2. `sh venus-manual.sh 1` 只加载依赖与 venus-core。观察 power and clocks ready、MDT loaded、PAS authenticated、HFI SYS_INIT complete，再确认 core bound。缺任一项都不能判定成功。没有视频节点符合本档预期。此档绝不自动进入第二档。
3. 第一档稳定后，重新 RAM 启动，执行 `sh venus-manual.sh 2`，按输出定位 qcom-venus-decoder。检查 v4l2-ctl -d /dev/videoN --all 和 --list-formats-out，实际节点号以脚本为准。用支持 h264_v4l2m2m 的 FFmpeg 和已知内容的 320×240、低帧率、逐行 H.264 Annex B 样本验证。保证系统只有一个可用的 H.264 M2M 解码器，检查 verbose 日志中的实际设备和解码器。示例命令为 `ffmpeg -v verbose -c:v h264_v4l2m2m -i sample.h264 -frames:v 9 -pix_fmt yuv420p -f framemd5 hw.md5`。另用 `ffmpeg -v error -c:v h264 -i sample.h264 -frames:v 9 -pix_fmt yuv420p -f framemd5 sw.md5` 比较 9 帧内容哈希。若工具链不支持该路径，不能用软件回退或仅出现 video 节点代替出帧证据。

## 已知边界

- v29_kmsg_utf8.log 显示早期请求 venus.mdt 失败并返回 -2，未留下 v29r6/r7 锁死现场。文件可读不保证内核 firmware_class 和 ueventd 能加载每个分片。
- v29r5 的 VIDEO.IR.1.2-00053-PROD-1 与 beyond2q 补丁记录的 00045 不同。MDT PT_LOAD 覆盖范围按页向上对齐为 5 MiB。保留 ACK 的 qcom_mdt_load 与 TZ PAS 认证，SM8150 不执行认证后 CP 范围设置。没有寄存器扫描、任意 S2CR 写入、强制 IOVA 重映射、无认证路径或调试轮询任务。
- 参考 firear/beyond2q-linux 8c429fa94a40 的 SM8150 队列、软中断、复位和时钟逻辑，在 ACK 驱动上重写。实际 DMA 地址由 DMA API 分配。若 HFI 无响应，先看 SMMU、PAS、IRQ 和状态日志，不能据此认定必须开启全局 skip-init。
- 仅做低负载验证。保持 240 MHz OPP 和 ACK 初始互连投票，未标定动态带宽。未采用 SM8250 表。ACK 的 HFI 6xx 共用接口保留了部分格式与能力假设，5.2 内部缓冲区走固件查询。固件协议、电源交接和解码出帧均待实机验证。
- 加载后持有运行时电源引用，主动阻止带固件的未验证休眠，可能增加功耗或导致系统挂起失败。MVS 分支启用时置 FORCE_MEM 位，不保证关闭后恢复原位。只做短测，测试后重新引导。不是日用版本。
- 本次不发布编码节点。vendor libqcodec2.so 含 /dev/video32 和 /dev/video33 字符串，不能证明实际打开路径，也不保证支持主线 V4L2 接口。不要伪造节点或软链接。出帧、Android Codec2 接入和自动加载分别验收。
