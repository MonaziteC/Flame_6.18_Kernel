# E · 延迟枚举后的 PAS 与 HFI 验证

实验沿用 B 的 Image、DTB、vendor 和配套模块。D 的设备树修改只在当次启动有效。已进入 D4 的同一次启动不要再执行 enum.sh enumerate。若已重启，按本目录 README 先完成 D。保持 SELinux Enforcing，不刷写分区，不运行 stage 2。

D 的实机日志中 156.858652 秒开始修改 status，156.866590 秒查到设备及分组 29。最后一条日志是 200.498016 秒。组号随启动变化。开始 E 前观察 D 枚举后至少五分钟，检查触控、ADB、屏幕关开及四个 remoteproc。若已经卡顿或发生 IOMMU fault，停止。

## 给 Dot

取生成 B 的同一份 artifacts/venus-manual.tar.gz。若没有该包但仍保留对应构建目录，在仓库根目录执行 `bash scripts/pack-venus.sh /path/to/B/out artifacts`。不要混用其他构建的模块。将压缩包和本目录的 stage1.sh 放进 Windows platform-tools。先核对构建来源，不以 uname -r 代替一致性检查。

使用和 D 相同的已授权 ADB root 环境。PowerShell 第一窗口持续采集，确认输出正常后保留窗口。

```powershell
.\adb.exe shell dmesg -w | Tee-Object -FilePath .\Venus-E-live.log
```

第二窗口运行下列预检。使用独立目录，若目录已存在，先确认其中没有旧包。遇到任何失败停止，不要触发加载。

```powershell
.\adb.exe shell mkdir /data/local/tmp/venus-e
.\adb.exe push .\venus-manual.tar.gz /data/local/tmp/venus-e/
.\adb.exe push .\stage1.sh /data/local/tmp/venus-e/
.\adb.exe shell "cd /data/local/tmp/venus-e && tar -xzf venus-manual.tar.gz && sh stage1.sh check"
```

预检只读检查设备和固件。若组中还有其他设备，保留输出先分析。通过后才单次执行下列命令，可能硬锁或重启。不要在线卸载或反复加载。

```powershell
.\adb.exe shell sh /data/local/tmp/venus-e/stage1.sh start
```

只加载核心及其依赖。核对 power and clocks ready、MDT loaded、PAS authenticated、HFI SYS_INIT complete 四条里程碑和 stage 1 bound。无视频节点符合预期。若系统仍可操作，短时复查后结束本轮。

```powershell
.\adb.exe shell sh /data/local/tmp/venus-e/stage1.sh status
.\adb.exe shell dmesg | Out-File -Encoding utf8 .\Venus-E-after.log
```

原版 VIDEOCC 没有实验性 FORCE_MEM 回调。HFI 队列、固件协议、时钟和 PAS 在此组合下未验证。stage 1 保持电源引用，可能发热或阻止休眠，测试后重新 RAM 引导 B。通过本阶段也不表示已解码出帧。
