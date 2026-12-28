# R11 静音实验

在 R10 的 apply.sh 完成之后，对已集成的内核树应用 R10-to-R11.patch 并在该树执行 sha256sum -c 指向 R11.sha256。保持原配置重新构建 Image。按原 R10 工作布局保留 r10/ramdisk，执行 bash feedback-dtb.sh r7/dtb r11/dtb。通过 QEMU 后使用 pack.py，沿用 R10 的 Windows 启动脚本并换用本目录 Test-Audio.ps1。脚本只识别协议 11，内部实验不进入默认 CI。

参考 [msm-extra 的 q6core.c](https://android.googlesource.com/kernel/msm-extra/+/0b448b2dd6284dd8817dd76eb25dfbf2dff64853/dsp/q6core.c) 和同版 include/dsp/q6core.h。采用 ASM DAI 的 DMA 设备和 SID，校验设备树及 IOMMU。只映射已核验的原厂拓扑所在的一页，等待匹配令牌的映射、注册、解除映射应答。没有注销其他客户端的拓扑。状态不明时冻结并保留该页至重启，避免 DSP 仍在访问时重用。步骤 33 至 37 分别检查拓扑、DMA、映射、注册和解除映射。内核日志区分 APR 发送失败和 DSP 返回状态。R10 的 EINVAL 是否由带内传输引起仍待真机确认。

仅增加 TERTIARY_TDM_TX_0 设备树参数，与 RX 共用帧时序。未接通 PCM42 和逐机保护，也未更改声卡名称或打开功放。Android 真实音乐流、硬件反馈和外放仍未完成。保留 R10 已验证的振动服务。没有整机验收结论。

本地通过 62 个文件重放、8 个模块 420 项符号检查、ARM64 编译、QEMU 启动流程、RAM 镜像校验、14 个模拟 ADB 场景。test_avcs.py 运行真实事务函数配合模拟传输，覆盖 10 种结果。transaction_test.py 模拟两种播放模式的 21 处失败和 9 个失效票据。两个测试均在包含 common 内核树的工作目录执行。QEMU 仍存在 flamelog 签名与四个驱动重复注册警告。没有验证真实 DSP 或扬声器。

| 文件 | SHA-256 |
| --- | --- |
| Image | e613051b7480b0e945aeea3ca01f73a71e549804f026740174a693e3d59a0b51 |
| DTB | 51ea6a2d44efe1303dd7efb37ee06f612aaf129103ebf5c820cf980374d169a2 |
| 2-ram.img | 8cd18970ee766d72c920898001a8101786cd3b9aff7bee37ad862c17a4fd7e72 |
| RAM ZIP | acf71251a2c150dcf51c4c5ee77c52fb1a930618217764dfd0eb9c81a2d8b047 |
