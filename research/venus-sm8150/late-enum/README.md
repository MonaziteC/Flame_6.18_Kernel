# D · B 包桌面后的单次枚举实验

基于 B（7fbd623）。只使用已实测启动的 B 两段镜像和同一次构建的 ACK 源码、输出目录。不要替换 DTB、重打包、刷分区或重编内核。不要将模块加入自动加载列表。没有 B 的对应输出时停止，不用其他版本的 Module.symvers 替代。仅供短时实机诊断，仍可能造成卡死或重启，先保存工作。

## 给 Dot 的构建步骤

在本目录执行 `bash build.sh /path/to/B/common /path/to/B/out`。只构建一个树外模块。核对 B 内核与输出来源，单靠 uname -r 不足以证明一致。将 kit 目录复制到 Windows platform-tools 下并命名为 Venus-D。若出现签名、符号或权限错误，保留原始信息，不更改系统保护设置。

## 只读预检

用 B 正常进桌面，等待五分钟。以下在 platform-tools 的 PowerShell 中运行。保持 SELinux Enforcing。先获取与上次 B 日志相同的授权环境。

```powershell
.\adb.exe root
.\adb.exe wait-for-device
.\adb.exe shell mkdir -p /data/local/tmp/venus-d
.\adb.exe push .\Venus-D\. /data/local/tmp/venus-d/
.\adb.exe shell sh /data/local/tmp/venus-d/enum.sh check
```

第一窗口执行以下命令，确认持续输出并保存到电脑。ADB 在硬锁前可能来不及传出最后几行。

```powershell
.\adb.exe shell dmesg -w | Tee-Object -FilePath .\Venus-D-live.log
```

## 单次触发

仅在 B 稳定、预检通过且实时日志已开始后，在第二窗口执行一次。

```powershell
.\adb.exe shell sh /data/local/tmp/venus-d/enum.sh enumerate
```

模块不使用 PAS、MMIO、额外时钟投票或固件加载，只通过 OF changeset 更新内存中的 status。平台总线本身可能配置 DMA、写入 SMMU 流映射、产生模块请求及触发供应者同步。不要加载 venus-core、venus-dec 或执行 venus-manual.sh。不要热卸载、解绑或重复触发。结束后重新 RAM 引导 B。

D0 表示准备更新状态。D1 与 D2 是平台总线 ADD 通知中优先级 +1 和 -1 的观察点，默认优先级 IOMMU 通知在其中，其他回调也可能同时运行。group=-1 表示该时刻没有分组。D3 是 OF 调用返回值和节点状态，D4 是平台设备查询。模块加载命令成功不代表枚举成功。任何日志缺失都不能单独证明故障点。

若设备仍可操作，观察至少五分钟，保存下列记录并确认驱动仍未绑定。若发生故障，保存已得到的日志并停止。

```powershell
.\adb.exe shell dmesg | Out-File -Encoding utf8 .\Venus-D-after.log
.\adb.exe shell "ls -l /sys/bus/platform/devices/aa00000.video-codec/; cat /sys/class/remoteproc/remoteproc*/state; getenforce; cat /proc/uptime"
.\adb.exe shell "cat /proc/modules" | Select-String -Pattern "venus"
```

本实验只检验延迟枚举，不能证明硬解码可用。C 进桌面卡死为用户观察，暂无其故障现场。
