# R12 Windows owner/readiness diagnostics (internal; no map, no audio)

基于 R11 Test-Audio.ps1 的 ADB 目标及回收设计，但 **没有沿用旧音频控制**。R12 已按最终内核安全决定取消 MAP/UNMAP/REGISTER、DMA 分配、任何 DSP payload 读或播放动作。新控件仅执行 read-only owner/readiness 查询；不修改音量、Instance ID、vendor、SELinux 或手机分区。

在已启动 R12 独立 RAM 包的 Pixel 4 桌面，确认振动正常。把 Test-Audio.ps1 放到 Windows platform-tools 目录（同目录已有 adb.exe），PowerShell 执行：

```powershell
.\adb.exe devices -l
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-Audio.ps1 -Serial FLAME618 -Root
```

上面 **默认纯只读**，-Root 是本次显式临时调试授权；若原本普通 ADB，脚本在结束后尝试恢复 uid2000。若已 root，则保持原来的状态。无需再次 RAM 引导或清除数据。R11 或其他具有同一内核版本号的旧镜像也只能读取诊断，不能进入新控制。

仅在确定是新增专用 owner-only 控件的 R12 编译包、桌面稳定且四 remoteproc 与振动仍正常时，执行一次明确的检查：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-Audio.ps1 -Serial FLAME618 -Root -OwnerCheck
```

- 未证明真实 q6asm-dai 平台设备、唯一 IOMMU group 成员和 DMA/DMA-FQ domain，或不是 Enforcing、日志不可用、振动回归、remoteproc 异常时，直接 STOP。日志列出实际路径、group 类型、成员和 DT iommus 原始字节；不会猜测总线号或 group。
- 显式检查只触发专用 `Flame AVCS R12 Command=1` 一次；严格核验 13 项 R12 初始向量，触发前开启持续 dmesg，同时使用 boot ID 防止串线，host 原子 attempt 文件防重复。内核另有独立的一次性停止控制。超时、掉线、错误绝不自动重试。
- 预期终态向量：`12 1 1 40 95 16 0 0 0 2 0 0 1`，step40 / EOPNOTSUPP 95 即有意**停止**，并非 MAP、REGISTER、出声、硬件修复或校准验证成功。终止退出码 2 表示预期安全停止；0 表示只读采集完成；1 表示其他错误/证据不足。较早失败阶段保留实测输出，禁止同一启动重试。
- `-MapUnmapOnly` 明确拒绝，不调用任何控制；旧 R11 mode 1/2 永不调用。
- 实机交付：请返回 `Flame-R12-*.txt`（完整顺序台账、当前内核 dmesg、之前的 kernel pstore、owner/状态）及 `*-live.log` / `*-live.stderr.log`（如执行 OwnerCheck）。只要 STOP 也应发回；若重启，使用默认采集命令取回新的 pstore，不重复 OwnerCheck。报告只发给开发协作者，kernel log 可能包含设备诊断信息。
- 不读取 pmsg，不清除 dmesg/pstore，不写 sysfs，不刷机，不加载模块，不修改权限/策略（唯一可选的调试权限为显式 -Root）。

## 离线验证

`python3 -B test_diagnostics.py`：19 项通过。测试直接抽取脚本的真实 shell here-string，在独立临时 sysfs/pstore mock 上执行：真实、无节点、错误兼容名、非 DMA、组类型未知、成员错或多成员、无绑定、重复 Q6ASM、remoteproc offline、pstore 有/无/拒绝、保留 pmsg 不读；另审计唯一新控制、前置门禁顺序和禁止 map 路径。

云电脑没有 PowerShell/Windows 或实体 adb 设备，因此 **没有执行 Windows PS5.1 真正入口，也没有实机确认其控制或回读**。测试 runner 不是其 PowerShell 解析器；不要把上述离线结果冒充真机结果。
