# Pixel 4 Venus 故障处理与解码缓冲区

内部实验基线 0a65d75。B 镜像和 CVP 032712 证据沿用 PROGRESS.zh-CN.md。真机最后确认 PAS 成功，CTRL_STATUS 连续全零。没有证明该次启动发生过看门狗中断，也没有新手机日志。以下修改不改变 PAS、安全内存配置和启动档位。

## 修改

1. VPU5 的看门狗位为 0x10。旧中断路径只记录状态。现在中断线程优先报告故障，停止读取消息队列。轮询阶段检测到已记录的系统故障会退出。
2. hfi_core_init 在持有 core->lock 时等待完成。全局 SYS_ERROR 曾先查找会话再通知核心，两处都会请求同一把锁。现在全局错误不查会话，先锁存故障并唤醒初始化线程，再取锁处理会话。等待者同时检查故障位，避免把错误唤醒当成完成。保留禁止自动重启 PAS 的行为。
3. 固件报告区从 4096 字节中扣除 4 字节长度字段，打印时限定为最多 4092 字节，不再写入结束符。拒绝短事件、无会话的会话事件以及长度仅符合编码器布局的短解码回复。
4. [Coral 4.14 缓冲区类型](https://github.com/aosp-mirror/kernel_msm/blob/6ef255005ceaae118d35fba8585de7ba1d4d5efb/drivers/media/platform/msm/vidc/vidc_hfi_helper.h#L163-L174) 定义 1 至 12。旧解析器在写完第 11 项后返回失败。SM8150 现在过滤本解码器未使用的 RECON 类型 9，保留其余 11 项和现有共享结构大小，拒绝重复、越界、截断及超长表。12 种类型来自头文件，手机实际返回的条目数仍未知。

## 复核

在 CVP 源码依次应用 trial.patch、transport.patch、fault.patch。old 是仅应用 trial.patch 的目录，new 是三者均应用的目录，均指向 drivers/media/platform/qcom/venus。

```sh
python3 test-trial.py "$new"
ASAN_OPTIONS=detect_leaks=0 python3 test-transport.py "$new" "$old"
ASAN_OPTIONS=detect_leaks=0 python3 test-fault.py "$new"
```

主机测试抽取驱动 C 代码，以 pthread 和信号量模拟内核互斥与完成机制，替代硬件中断、设备及部分回调。看门狗和 SYS_ERROR 均在初始化持锁时注入，得到 -EIO，未进入 CORE_INIT。另测重复故障、短事件、满页报告、11 和 12 项缓冲表及异常数据。旧版第 11 项失败可复现。ASan 和 UBSan 开启，跟踪环境下关闭泄漏检查。上一轮 DMA 和传输回归均通过。

B 内嵌配置、ACK 3dd93d5f1d92、clang 19、arm64 -Werror。核心 174 个符号版本匹配 B，解码器 72 个匹配 B，49 个匹配核心。缺原 vmlinux，未生成模块 BTF。未在手机加载，不作为刷机包或首帧证明。
