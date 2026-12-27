# H · SM8150 启动超时现场采样

G 实机两份日志一致。192.562670 秒 PAS 认证成功，192.565080 秒队列就绪，194.801940 秒 CTRL_STATUS 轮询 2000 次全为零。随后 PAS shutdown 返回 0，probe 返回 -110。改变队列分配时机仍未完成启动握手。日志未证明固件读过队列。

H 保留 G 的启动顺序。仅 SM8150 轮询耗尽且状态为零时，在 PAS shutdown 前取一次快照。额外读取的状态不改变超时判定。未增加硬件写入，未改 DTB、VIDEOCC、SMMU 或 vendor。此版只做定位，未编译、未实测。即使持有电源引用，异常状态下读 MMIO 仍可能触发总线异常或卡死。

## 给 Dot

1. 在已应用 G 的独立源码副本只追加一次 patches/drivers/0010c-media-venus-sm8150-timeout-snapshot.patch。从固定 ACK 开始则按 scripts/build.sh 的顺序应用全部补丁，确保 0010、0010a、0010b、0010c 各一次。复用 G 的工具链与 B 匹配的配置、符号版本，增量编译 venus-core.ko 并完成 modpost。确认模块含 SM8150 H0 与 H4 字符串，按 G 流程用 scripts/pack-venus.sh 更新 venus-manual.tar.gz 和 SHA256SUMS。
2. 用原 B 两阶段 RAM 包重新引导，保持 SELinux Enforcing，不刷写。按 README.md 做 D 枚举，确认 D4、设备未绑定和四个 remoteproc 正常。G 从 D4 到 probe 约 23.5 秒，这次建议观察五分钟并记录间隔。
3. 先在 platform-tools 的 PowerShell 开实时日志。

```powershell
.\adb.exe shell dmesg -w | Tee-Object -FilePath .\Venus-H-live.log
```

4. 在另一窗口按 [STAGE1.md](STAGE1.md) 使用新包和原 stage1.sh，目录统一换成 /data/local/tmp/venus-h。检查通过后仅执行一次 stage 1 start。保存终端输出。不要热卸载、同次开机重试、进入 stage 2 或加载解码器。异常立即停止。若仍可连接，另存日志后结束实时采集。

```powershell
.\adb.exe shell dmesg | Out-File -Encoding utf8 .\Venus-H-after.log
```

## 判读

保留 F 和 G 前缀。若再次全零超时，按顺序查看以下行及 PAS shutdown、probe 结果。若中断，保留最后一行。

- H0 为软件缓存的 IRQ 状态，不能据此断言硬件从未发出中断。
- H1 为 wrapper CPU 状态、WFI 位、AXI halt 请求寄存器和硬件版本。请求值不代表确认，单次 WFI 也无法判定固件是否正常执行。
- H2 为 CTRL_INIT 与状态回读。命令可能自清或无有效读值。若状态此时才非零，记录原值，仍按原超时返回。
- H3 对照本次 F/G 的主队列地址、区域大小、队列表和 SFR，检查 info。回读一致不能证明固件能访问 DMA 映射。
- H4 为时钟框架报告的频率，不能证明物理时钟已开启。
- 若未全零超时，预期没有 H 行。只有 HFI SYS_INIT complete 和 stage 1 bound 均出现才算第一阶段通过，解码出帧需单独验证。
