# R13 Windows 本地 DMA-BUF 验证（不是 DSP 验证）

进入新 R13 RAM 启动镜像桌面，使用原 platform-tools 目录，把 Test-Audio.ps1 放于 adb.exe 同目录。默认只读，用户明确选择 -Root 才临时启用 adb root 并在结束后尝试还原。

```powershell
.\adb.exe devices -l
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-Audio.ps1 -Serial FLAME618 -Root
```

新 R13 镜像明确且桌面、振动保持正常时，另有显式一次性本地 DMA-BUF 测试：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-Audio.ps1 -Serial FLAME618 -Root -LocalDmaCheck
```

脚本先确认真实独立 /audio-calibration OF 设备，flame-core-calibration-owner 驱动，唯一实际 IOMMU DMA/DMA-FQ 成员和真实绑定的 CORE OF identity（静态 SID 0x1b21、不同于 ASM group；报告不输出 DMA 地址）。任何未绑定、非独占或身份无法确认情况都会直接停止，保留日志。先开启持续 dmesg，真实 R13 控件初始向量核验两次且 boot ID 不变后，只触发一次 Flame AVCS R13 Command=1；不调用旧 control，不进行 DSP GET_STATE/MAP/REGISTER/真实读出，不解除静音。内核只进行自己的正常本地 attach/map/unmap/release，host 不操作地址。

预期终态 `13 1 1 45 95 16 15 0 0 2 2 0 1` 与四条真实日志（LOCAL-BEGIN、V3 coverage=0xf bytes=4060、LOCAL-CHECK released(no DSP access)、LOCAL-END）都吻合，才报告 EXPECTED STOP；退出码 2 为预期安全停止，不代表出声或 DSP 校准成功。退出码 0 为默认只读采集完成；1 为异常或缺失证据。其他 stage/errno 均保留真实回读，不重复执行。-MapUnmapOnly 与旧 -OwnerCheck 显式拒绝。

返回本地 `Flame-R13-*.txt` 与 `*-live.log`（若有）。kernel ring 仅保留当前可读取窗口，非从0秒的完整开机；同时读取之前 kernel pstore（不读取 pmsg，不清日志），正常状态记录包括四 remoteproc、振动、ALSA、SELinux。若手机卡死或重启，保留原 live log 和下一次只读 pstore，不重复此次测试。

离线 python3 -B test_diagnostics.py 执行真实 shell 语句的 sysfs/pstore fixture；云电脑没有 Windows/PowerShell/实际设备，尚未运行此 R13 PS5.1 或实机入口。
