# G · PAS 认证后分配 HFI 队列

F 双份日志确认 wrapper 时钟写入已提前，PAS 认证成功，CTRL_STATUS 在 2000 次轮询中全为零，probe 返回 -110，PAS shutdown 返回 0。主队列 0xdfc00000、DSP 队列 0xdf800000、SFR 0xdfbff000。地址是 DMA API 的分配结果，不能据此确认固件已读取队列，不要写死这些值。

[Pixel 4 下游 venus_hfi.c](https://android.googlesource.com/kernel/msm/+/refs/heads/android-msm-coral-4.14-android13/drivers/media/platform/msm/vidc/venus_hfi.c) 的顺序是 __load_fw、__interface_queues_init、__boot_firmware。G 只验证 DMA 队列分配时机。PAS 返回成功后才分配主队列、SFR 和 DSP 队列，完成初始化及写屏障之后开启 IRQ。分配失败时跳过尚未启用的 IRQ，走已有 PAS shutdown 和统一销毁路径。保留 F 的时钟配置与日志、原版 VIDEOCC、标准 DMA API、相同 CTRL_INIT 值与轮询上限。无全局 SMMU 修改，不更改 vendor 或固件。

## 给 Dot

1. 在 F 的独立源码副本上只追加一次 patches/drivers/0010b-media-venus-sm8150-queues-after-pas.patch。若从固定 ACK 重新构建，按 scripts/build.sh 顺序叠加 0010、0010a、0010b，勿重复应用。按 F 的工具链和 B 的配套配置、符号版本增量编译 venus-core.ko，完成 modpost，检查模块含 SM8150 G: queues ready 字符串，更新 venus-manual.tar.gz 和校验清单。
2. 使用原 B Image、DTB、ramdisk 和 vendor 重新 RAM 引导。勿在 F 超时后的同一次启动重试。按 README.md 运行 D，确认 D4、设备未绑定及四个 remoteproc 正常。枚举后至少观察五分钟。F 的 D4 到 probe 只有约 48.6 秒，请记录 G 实际等待时间。
3. 按 STAGE1.md 用新模块包及原 stage1.sh，目录换成 /data/local/tmp/venus-g。先开持续日志，检查通过后只执行一次 start，禁止 stage 2 和解码器加载。
4. 保存终端输出及下列日志。模块中保留前一版的 SM8150 F: 前缀。须同时看到 G 标记，避免误用旧模块。

```powershell
.\adb.exe shell dmesg -w | Tee-Object -FilePath .\Venus-G-live.log
```

在另一窗口于测试后执行

```powershell
.\adb.exe shell dmesg | Out-File -Encoding utf8 .\Venus-G-after.log
```

## 判读

- G: PAS authenticated 后未出现 G: queues ready，先检查内存分配错误、IOMMU fault 和 PAS shutdown 结果。
- queues ready 后比较 CTRL_STATUS 首末值、次数和队列地址。若仍为零，说明这一调整仍不足以完成握手，不能直接判定 SMMU、固件 CPU 或时钟是哪一项出错。
- 只有 HFI SYS_INIT complete 与 stage 1 bound 同时出现，才确认本阶段成功。硬解码出帧另行验证。
- 此版未编译及实测。认证后建立 DMA 映射仍有硬锁风险。出现异常立即停止，不热卸载、不在线重试。即使成功也只进行短测，避免持续持有电源引用。
