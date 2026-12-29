# Pixel 4 Venus 硬解路径与回归记录

基于 db5dd64 的内部实验。仍以 B 延迟枚举、CVP 032712 真机记录为依据。旧版 PAS 成功，CTRL_INIT 回读 3，2000 次 CTRL_STATUS 全零，随后 PAS shutdown 返回 0。下面的 NS、DMA、总线和握手修改都没有手机实测。

## 分阶段验收

|阶段|通过条件|证据|
|---|---|---|
|1 平台枚举|桌面稳定后延迟枚举，取得独立 IOMMU 组|旧 D 真机得到组 29。开机直接启用曾卡死|
|2 资源与固件|电源、时钟、桥复位流程返回成功，MDT 加载且 PAS 认证成功|旧 CVP 通过。不能证明固件已执行指令|
|3 队列与控制握手|普通流映射、主队列和 DSP 队列正确，CTRL_STATUS 初始化位有效且无错误位|当前阻塞。旧版寄存器读回正确，未收到就绪信号|
|4 HFI 系统初始化|发出 SYS_INIT，收到无错误的对应应答，确认 stage 1 绑定|离线模拟覆盖部分协议，尚无真机应答|
|5 解码会话|注册 V4L2 解码节点，H.264 SESSION_INIT 成功，取得缓冲要求|模块已编译，静态能力表不算通过|
|6 第一帧|送入已知 H.264 码流，处理分辨率变化，取回原始帧，按有效区域与软件参考比对|未验证|
|7 稳定解码|连续解码、多次开关会话、EOS、seek、休眠恢复，检查超时与资源释放|未验证|
|8 Android 接入|核实 Codec2 服务、节点、控件、事件、缓冲和权限。由 MediaCodec 选中硬件组件并在驱动侧确认同一会话出帧|未验证。现有 QTI 库中出现固定 /dev/video32、/dev/video33 和私有事件，Venus 动态分配节点，需实测接口兼容性|
|9 播放验收|播放器持续渲染，确认无软件回退，统计掉帧、功耗、音画同步，再逐项扩展其他编码格式|未验证|

## 本轮改变

- [原厂 cnoc](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/arch/arm64/boot/dts/qcom/sm8150-vidc.dtsi#L59-L67) 的 1000 在 [__devfreq_target](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L1034-L1043) 按 kB/s 转换。修正恢复及回滚时 cpu-cfg 的请求值 125 → 1000 kB/s。缺少路径时停止。video-mem 维持原请求。请求值不代表实际带宽。
- [原厂轮询](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/venus_hfi.c#L1265-L1291) 在 CTRL_INIT 后立即开始。用 256 次 50–100 微秒的轮询替代最初固定等待 20 毫秒，保留随后 2000 次慢轮询。单独的 idle 或 PC-ready 不再提前退出。
- 命令队列先发布写指针再检查中断需求。消息队列设置接收请求后重读写指针，校验索引、对齐与已发布长度。SYS_INIT 拒绝截短应答。仅解析已知布局的固件属性，遇到未知布局保留未确认状态。显式解码掩码可否决静态 H.264 能力，缺少掩码时仍需真实会话验证。

## 复现与限制

从 CVP 源码先应用同目录 trial.patch，保存为旧树，再应用 transport.patch 到另一份副本。两份目录参数均指向 drivers/media/platform/qcom/venus。未改自动构建和已固定归档的手机脚本。

```sh
python3 test-trial.py "$new"
ASAN_OPTIONS=detect_leaks=0 python3 test-transport.py "$new" "$old"
```

测试抽取两版 C 函数并模拟寄存器、固件生产者和静态能力表。ASan 和 UBSan 开启，当前跟踪环境不支持泄漏检查。合成的短脉冲、先忙后就绪、等待边界来包、不完整发布、固件明确不支持 H.264 五项在旧版复现差异。另测六种跨环位置、命令字节及错误应答。持续全零时新旧均超时。合成信号不证明旧手机曾短暂就绪。此前 1537 个页面替换及 22 条探测路径仍通过。

B 配置和导出表、ACK 3dd93d5f1d92、clang 19、arm64 -Werror。核心 174 项导入匹配 B，解码器 72 项匹配 B、49 项匹配配套核心。缺原 vmlinux，未生成模块 BTF。未测试中断硬件、实际 SMMU、TZ 或出帧。优先验证 NS 与无额外 SCM 的启动路径，VIDEO_VAR 保持独立，未确认安全侧兼容前不执行。
