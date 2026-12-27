# F · SM8150 VPU5 启动时序对照

E 在 620.639878 秒完成 PAS 认证，622.864725 秒报告 failed to reset venus core，随后 probe 返回 -110。这个报错来自 venus_run 中的 venus_boot_core，发生在发送 SYS_INIT 之前。E 没有打印 CTRL_STATUS，不能断言它始终为零。直接请求固件的 -2 已由 ueventd 回退处理，不需要修改 vendor。

F 对照 [Pixel 4 下游 venus_hfi.c](https://android.googlesource.com/kernel/msm/+/refs/heads/android-msm-coral-4.14-android13/drivers/media/platform/msm/vidc/venus_hfi.c) 的 __prepare_enable_clks、clock_config_on_enable_vpu5 和 __load_fw 顺序。把原有两次 wrapper 时钟写入移到 pm_runtime_get_sync 成功之后、装载 MDT 之前。寄存器基址、值和写入次数不变。继续用 B 的原版 VIDEOCC，不增加 SMMU 改动，不改 CTRL_INIT、轮询上限、队列结构、PAS 认证或固件。额外打印既有轮询的首次与末次状态、次数、DMA 地址及失败回收时的 PAS shutdown 返回值。未实测，提前写入仍有硬锁风险。

## 给 Dot

1. 保留 B 的原始镜像、原始源码和模块输出。用 B 同一次构建环境的独立副本，确认 ACK 为 3dd93d5f1d922d5aa97103f2322c46b724c62e17，已有 B 的 0010 补丁和 CONFIG_VIDEO_QCOM_VENUS=m。只追加 patches/drivers/0010a-media-venus-sm8150-wrapper-before-mdt.patch 一次。从干净 ACK 走分支全量构建时由 scripts/build.sh 自动按顺序应用，不要重复打补丁。
2. 用原 Clang、配置和符号版本增量编译 venus-core.ko，完成 modpost。用仓库根目录的 `bash scripts/pack-venus.sh /path/to/F/out /path/to/F/artifacts` 重新生成配套 venus-manual.tar.gz 及校验清单。检查包内 venus-core.ko 包含字符串 `SM8150 F: wrapper clocks configured before MDT`，并核对 vermagic 和依赖。保留签名及系统安全策略。未确认匹配前不要加载。
3. 重新 RAM 引导原 B，保持 Image、DTB、ramdisk、vendor 与 D/E 一致。不得在 E 失败的同一次启动里卸载、重试或重新绑定。按 README.md 重做 D，确认 D4、设备未绑定、四个 remoteproc 正常并稳定五分钟。
4. 使用本目录 STAGE1.md 的流程，用新包和原 stage1.sh，设备端目录换成 /data/local/tmp/venus-f。第一窗口先打开 `.\adb.exe shell dmesg -w | Tee-Object -FilePath .\Venus-F-live.log`。第二窗口先执行 check，通过后只执行一次 start。若失败也保存 `.\adb.exe shell dmesg | Out-File -Encoding utf8 .\Venus-F-after.log` 和终端输出。禁止 stage 2、加载解码或编码模块以及热卸载。

## 结果判读

- 没有 F 标记时先核对模块和此前的 probe 错误。仅出现 PAS authenticated 不能判定 HFI 已启动。
- first=0、last=0、polls=2000/2000 表示所有采样均为零。若末值非零，按 CTRL_STATUS 的 bit 0 和错误字段 0xfe 解释，避免把高位状态误判为就绪。
- bit 0 置位且无错误，随后仍超时，需要区分 HFI 消息队列和中断应答。以 HFI SYS_INIT complete 和实际 stage 1 bound 同时出现作为本阶段成功标准。
- 若 PAS shutdown 非零、出现 SMMU fault、远端处理器异常或卡死，保存日志，停止当次测试。即使通过，也没有验证实际出帧。
