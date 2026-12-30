# Flame ashmem / memfd scratch 回归（独立测试件）

基于 ACK `3dd93d5f1d922d5aa97103f2322c46b724c62e17` 的 Rust ashmem UAPI 与 `mm/shmem.c`。这是验证内核基础共享内存/兼容接口的工具，不是音频修复，不安装组件，不判断扬声器已经有声音。

## Windows 实机（后续由用户自愿执行，不是自动部署）

把 `probe-a64`、`probe-a32`、`Test-FlameAshmemUapi.ps1` 放在 platform-tools 的同一目录。已正确启动升级内核、桌面及普通 ADB shell，SELinux Enforcing。此脚本不会自动切换 adbd root 状态，不刷、不重启、不改变系统属性/权限/服务或播放音频。

```powershell
powershell -ExecutionPolicy Bypass -File .\Test-FlameAshmemUapi.ps1
```

如发布者给出**精确** `uname -r`，加 `-ExpectedRelease '精确值'`；不传则只记录当前版本，不声称匹配指定构建。固定 ADB serial `FLAME618`，每次命令均明确选择。检查 shell UID2000、`u:r:shell:s0` 和 Enforcing，否则立即停止。只新建自己的临时目录并对新创建的两个 ELF 设置 owner-only execute；校验本地和远端 SHA-256，结束只删除该目录内这两个文件。每条命令有限超时（探针自带 alarm，子进程带 poll/wait 超时）。收集成一个 `Flame-Ashmem-UAPI-*.txt`，发这一个即可。

退出 0: 两种 ABI 的 required scratch UAPI 测试均 `PASS`；退出 1: 至少一个失败/被拒绝；退出 2: 前置条件或执行/清理失败。正向输出中的 BLOCKED 只表示普通 shell 当前没有权限或功能不可用，不得借此推断目标音频/传感器 HAL 域如何。**不要为通过测试改变权限、标签或关闭 SELinux。**

## 验证项

- Android raw `/dev/ashmem` 与 `/dev/ashmem<boot_id>` 均为同一个 char rdev；分别 open 并执行名称/尺寸、first mmap 后拒绝改名/扩容、两种字长 GET_FILE_ID 及 canary 防越界。QEMU 单独无 Android ueventd 时不冒充 UUID 节点验证，显式报告 SKIP。
- 自己的一页 scratch，真实 UNPIN / GET_PIN_STATUS / PIN，记录返回的实际 purged 状态（没有全局 purge、没有 toggle）。注意 ACK Rust 的 GET_PIN_STATUS 虽由 `_IO` 编码，但实际仍读取 `struct ashmem_pin`，所以传入自有范围指针。
- 仅移除写权限，检验不能恢复，新共享可写 mmap 必须被拒，已有映射仍可使用；关闭 fd 后映射仍活着。永不 mmap EXEC。
- 实际 memfd_create + ftruncate 7680 bytes（历史音频故障点）、GROW/SHRINK seals、真实 memfd 的 ashmem 兼容 GET_NAME/SIZE/FILE_ID 和不支持的 setter 返回 EINVAL、SET_PROT_MASK 产生 F_SEAL_FUTURE_WRITE、禁止新增共享写映射。memfd 的 PIN/UNPIN 兼容返回不等于真正的 shrinker 验证。普通匿名 tmpfs FD 的 GET_SIZE 应 ENOTTY；只有自己的目录是 tmpfs 才运行，此项在 Android `/data/local/tmp` 通常明确 SKIP。
- A64 -> A32 和 A32 -> A64：通过真实 AF_UNIX `SCM_RIGHTS` 传递各自的 RAW 与 MEMFD scratch fd，接收进程实际 exec 对应 ELF，无继承测试 fd；跨 ABI 比较同一 file_id 低 32 bits、尺寸、共享 marker；发送进程关闭 fd 并发 gate，接收进程才写入、关闭 fd，发送方旧映射验证真实可见字节。错误/未启动/超时不冒充成功。
- 可附带只读采集现有音频/FM Q 相关关键日志的最多 60 行；不触发播放、不主动调用 HAL；没有错误行不代表成功。`ACTUAL_HAL_FMQ=NOT_EXERCISED`，实际 Android HAL/FMQ、保护门禁及安全出声仍需要独立验证。

## 独立 QEMU 测试（仅集成工程师）

`probe-a64` 与 `probe-a32` 是使用原有 Android NDK r28c 产生的 ARM64 / ARM32 EABI5 静态二进制，API=30。无需 Android `/system/bin/linker*`。在独立的测试 initramfs 中 mount devtmpfs 于 `/dev`，mount 自有 tmpfs 于 `/tmp`，确认 ACK ARM64 COMPAT=y。再依次执行，不改现有启动镜像：

```sh
/bin/probe-a64 --qemu --peer /bin/probe-a32 --tmpfs-dir /tmp
/bin/probe-a32 --qemu --peer /bin/probe-a64 --tmpfs-dir /tmp
```

必须检查两个真实进程退出 0 和分别 `SUMMARY mode=QEMU ABI=64/32`、各自跨 ABI 输出 opposite receiver bits、raw 与 memfd。不要把 QEMU root 环境当作真机 Android DAC/SELinux/FM Q 通路证明。

## 编译与本次实际验证

不下载工具链：设置 `ANDROID_NDK_HOME` 为现有 NDK r28c 目录，然后运行 `./build.sh`。双 ABI 编译 `-Wall -Wextra -Werror`，静态可执行，无 PT_INTERP；两次重新构建二进制 SHA 一致。源包含编译期精确 ioctl 常量断言。`host-test.txt` 是当前 Linux x86_64 主机**真实**匿名 memfd、7680 bytes 与共享 FD 生命周期、seal、普通 tmpfs ENOTTY 一共 18 条逻辑测试全绿；host 同字长不冒充 ARM32/64 跨 ABI 验证。`host-negative-test.txt` 的不存在 peer 路径应退出 1。PowerShell 7.7 AST 语法检查通过，并使用明确模拟的本地 adb 验证普通成功、UID0拒绝、32位测试失败、release不匹配（退出码0/2/1/2）。模拟日志不作为实机证据。

**本次未启动新 QEMU、未访问手机、未修改厂商/内核文件。**
