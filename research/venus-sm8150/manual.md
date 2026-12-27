# Flame v29r8 C 包，单独验证设备枚举

B 包 7fbd6236ecfa80334eaea402c4df71396cad956b 的实机记录显示系统已完成启动，四个 remoteproc 运行中，SELinux Enforcing，Venus 节点 disabled。A 与 B 的源码差异是 VIDEOCC MVS 回调。没有 A 的故障现场或时钟调用证据，仍需隔离验证。

从已成功启动的 B 包取出单独的 DTB。在本分支执行以下命令。脚本检查原节点、v2 SID、SMMU、时钟相关电源域和改回原状态后的完整设备树一致性。

```bash
bash scripts/venus-dtb-enumerate.sh B.dtb C.dtb
```

打包时只换 2-ram.img 内的 DTB。复用 B 的原始 Image、ramdisk、命令行、1-loader.img 和 vendor，不重新编译，不刷分区。核对最终包解出的 Image 和 ramdisk 哈希与 B 一致，DTB 哈希与 C.dtb 一致。不要执行 venus-manual.sh，不把任何 Venus 模块放入自动加载目录。C 仍用 ACK VIDEOCC，不启用 qcom,skip-init。

使用原 Probe.ps1 -Boot 进入系统。在 platform-tools 目录运行以下命令。把本分支的 scripts/venus-enum-check.sh 复制到该目录。使用 B 包相同的授权 ADB 环境。

```powershell
.\adb.exe root
.\adb.exe wait-for-device
.\adb.exe push .\venus-enum-check.sh /data/local/tmp/
.\adb.exe shell sh /data/local/tmp/venus-enum-check.sh
.\adb.exe shell dmesg | Out-File -Encoding utf8 .\Venus-C-start.log
```

确认桌面、触控、屏幕关开、USB 与 ADB，观察至少五分钟。再次运行检查脚本并保存 dmesg。发现异常停止，不加载 PAS。检查通过仅代表枚举成功，不能证明固件或解码功能。若 C 失败，保留 B 及两份打包哈希，不恢复自定义 MVS 回调。
