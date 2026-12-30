# Flame Android 17 厂商 SELinux 严格政策收敛（研究件，非安装包）

范围：普通传感器 registry、SSC/CHRE 原生 SDSP 迁移所需厂商级政策构建门槛。保持 F18 音频、图形、USB、蓝牙行为以及物理 persist 只读。此目录仅源级研究、机械验证和结果。未启用 seed、未改 Android system、handoff 或 prepare、未刷设备，未使用 -N/permissive。不会用这份政策生成 vendor。

## 真机证据

真机 20261230-220130 日志 UID=2000、Enforcing、policyvers=35、mapping/genfs 202604，vendor 和 odm 无 precompiled_sepolicy。以下10条真机 CIL SHA256 与本地严格编译输入全部一致：

| 设备CIL | SHA256 |
|---|---|
| system plat_sepolicy | db2d7b1a10a3f25226cf9f88ac1c20c02ce19ab0edca75a6bbac428cb9847737 |
| system mapping | 34f9db1571f43aab25ee785130fb2a080c99a49bd87a8a8a4f5c574969b5365e |
| system genfs | 3bdfcfba699936cb12d007fee7bca2feb1a88c75cc947f98b14c55fe4932b0d3 |
| system_ext policy | d0609e0b492339a5c16cc516f4f9ab0ff6f3096975874b9aa55d238b6842b227 |
| system_ext mapping | ec80406c635d854adeb5e6c6b3c873b7e3c10a8ad6c0187ab6766026d55c3b15 |
| product policy | 3fdd81946eae3ab1941b1cfae1609f19edc395c2730a3a1ff4c82faf53597325 |
| product mapping | 56d5362e5581774dfdb7e7a662a08480e3e703b49e6e30395ee0f23c5518060c |
| vendor public versioned | 46ad272fed1b5320a0ccb36da29bc4c538c0d697fb819d967d25583bd65c882a |
| vendor policy | 5caaf89425af5d550d19e1f1b7f40f70923b5f15f60afdac20c6ad8d018f7cdc |
| odm policy | 01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b |

真机 vendor policy 基线已有14个严格 neverallow/neverallowx 断言失败。基线和 seed 原先严格编译失败完全相同，不是输入版本不匹配；不能关闭断言来解决。

实际系统 init.rc SHA fbb9c80c87f31fd728c0657f30b38c68a5c02d5e066d2003dc7a1eaecfe49b3d：575 post-fs，582 late-fs，691 early_hal，1263 hal，1265 core。故有机会在传感器消费者前完成 post-fs registry。实际 vendor init.flame618.rc SHA 4e22e446af152be31b8026dba70c429a20c4efb831d8002c2228c09169ea7812，仓库 F15 vendor.py 重建预期值 8535c3f848508e0be4494e106b084c76fdb93e26231309a5062aee959d9e35cd；尽管 CIL 完全相同，真实 RC 不同，不可用预期文件重写实际 vendor。待取得真实 RC 源码再定实际 DSP 时序。真机 mountinfo 中同一 8:2 persist source 和 audio child RO/nosuid/nodev/noexec/noatime，superblock RO,norecovery；UID2000 无权列 sensor registry，不可将 Permission denied 等同不存在。

## 14个失败逐类与正规修复

| 断言数 | 对应历史 vendor.policy.cil 规则 | 正规收敛 |
|---|---|---|
| 7 | 原13022 的 vendor_init use_memfd_prop setter；原13245/13246 default_prop set/read | 新旧共享内存真实驱动 UAPI 共存后移除越权 setter；查真实属性标签，仅保留合规的类型授权 |
| 2 | 原13227 appdomain→sysfs_gpu file；13230 appdomain→mapper_service find | 由 Android17 原厂已有正常 app GPU/mapper 权限接管，拒绝 isolated_app 的越权 |
| 4 | 原13210 rmt_storage generic socket ioctl；13296 BT generic socket ioctl；13297 BT bluetooth_socket ioctl 无界 | 只保留真实 socket class/ioctl xperm |
| 1 | 原12979/12982/12985 surfaceflinger/bootanim/system_server generic sysfs file read | 限定已有 sysfs_gpu 类型，已知 DRM 节点；目录、链接和 HWC 权限不动 |

### 图形（三个断言）已经源级落实

基线已含精确 sysfs_gpu genfscon：平台 soc/soc@0 下 2c00000.gpu、ae00000.display-subsystem，9c400000.framebuffer，/class/drm，/dev/char/226:{0,1,128}；backlight 子目录保留 sysfs_leds 覆盖。实际 F15 32/64位 libdrm.so 含 /sys/dev/char/%d:%d/device 与 OF_FULLNAME/OF_COMPATIBLE。Android17 [libdrm 实现](https://android.googlesource.com/platform/external/libdrm/+/refs/tags/android-17.0.0_r1/xf86drm.c) 对应 DRM 节点的 platform uevent；没有理由授予全部 sysfs 普通文件读。

graphics-audit.py SHA-lock 完整 actual vendor CIL，将三条 core generic **file** allow 改为 sysfs_gpu；目录遍历、链接和 HWC/allocator 原规则不动。去掉两条 all-app 冗余 grant 后，Android17 原厂 gpu_sphal_domain 与 graphics allocator client 已保留合法 GPU/mapper 权限。所有70个 appdomain 类型和三个 core 域，每域8项 GPU file perms + mapper find，共657项 AV 查询，变化仅 isolated_app 的9项本来禁止的权限。包括普通应用、priv-app、surfaceflinger、bootanim、system_server、isolated_compute_app 的结果相同。graphics-av-matrix.py 只查询已经存在的 host audit binary，不创建或装载系统策略。

局部 source diff graphics-only.diff SHA b7b7e2ce6c151084c94a45d136714b85f613fde8c424f9369987ad55e60e1ca3。严格 secilc35 -m -M true -G -c 35，无 -N，原14个断言失败降到11个；三个图形断言消除。Log SHA 97942e538cc7496e186b32453c2051e0c4f35413ff4e938efa8848d6d4236a77，仍 rc255，非部署状态。静态权限比较不替代最终冷启动、90Hz、HWC、普通应用及 WebView 图形回归。

### 属性（七个断言）：不能破坏既有音频/FMQ

同政策 F6/F15 vendor 的 /etc/init/flame_memfd.rc 在 early-init,post-fs 强制 sys.use_memfd=true。受限系统属性 use_memfd_prop 不应由 vendor_init 设置。历史 Flame 6.18 没有 ashmem，音频/FMQueue 依赖 memfd + ACK memfd_class。直接删除 setter 可能令旧 vendor libcutils 尝试不存在的 /dev/ashmem*；[PixelOS Android17 源](https://github.com/PixelOS-AOSP/android_system_core/blob/seventeen-qpr2/libcutils/ashmem-dev.cpp) 的自动选择依赖真实 vendor API level 与调用 target SDK。不可伪造 API、更换属性标签来规避限制。

真正的 vendor+kernel 路径：指定 ACK 3dd93d5f... 自带原生 Rust ashmem 驱动 drivers/staging/android/ashmem.rs、range/shrinker/shmem；GKI 配置 CONFIG_RUST=y、CONFIG_ASHMEM=y。现有 Flame 缺有效 Rust 工具链，故未启用 ashmem。需独立 ACK 对应 Rust/clang/bindgen/rust-src 编译，Android ueventd 建立真实 ashmem<bootid>、正确设备标签、完整 ashmem ioctl/mmap 语义和 memfd 共存，以及 Android audio/HIDL FMQ 两侧和 PCM 数据验证。完成这一正统 UAPI 路径、查实际 ro.vendor.api_level 和 sys.use_memfd 后，才可移除 flame_memfd.rc 越权 setter 和对应 allow；目前不能删除。

同基线 /vendor/build.prop 有 persist.sys.disable_rescue=true（历史 v13 注释）。检查 F6/F15 /etc/init 和 /etc/init/hw 的87个实际字面 setprop、82个唯一键，与可取得的 Android17 平台 property_contexts 源以及 exact vendor context 皆可分类，唯一 use_memfd_prop setter 就是 flame_memfd.rc。参考 context 中 persist.sys. 映射 system_prop，无理由为该旧 rescue key 加 default_prop 无界授权。先实机查 getprop -Z persist.sys.disable_rescue 与必要属性的具体类型。若确是 system_prop，现有合法类型授权与现有行为保持不变，只去掉泛 default_prop 权限；若实际另有未标记键，查合法所有者/调用方，不扩大默认类型。不要自行改 rescue 值（部分 Android CrashRecovery 版本仍使用旧键）；[Android17 属性源](https://android.googlesource.com/platform/system/sepolicy/+/android17-release/private/property_contexts) 与确切 PixelOS framework 需要核对。

### Socket（四个断言）：实际 class 和 command

F15 policycap extended_socket_class 已启用。ACK security/selinux/hooks.c:1285/1307 将 PF_BLUETOOTH/PF_QIPCRTR 归类到 bluetooth_socket/qipcrtr_socket。实际 F6/F15 工程 BT AIDL HAL ELF SHA 2fc39f2afbd1d5b3a6f706042d9c268ac1a39816a40949d665a05859c8247024；独立反汇编唯一 ioctl@plt 0x355c，w1=0x400448ca、fd from socket(AF_BLUETOOTH=31,SOCK_RAW|CLOEXEC,BTPROTO_HCI=1)；ACK include/net/bluetooth/hci_sock.h:69 确认为 HCIDEVDOWN。仅为 bluetooth_socket 增加真实 xperm 0x48ca，保留 base ioctl/getopt/setopt/shutdown，去掉 generic socket 的 ioctl，其他 perms 不变。

同基线 rmt_storage static ELF SHA 2c661470e2fc207d507ad9184da546d5fb6a1a2d143f331a0e97c3a98c867619；主链 0x4007a8→0x400b44→0x400b60 socket syscall AF_QIPCRTR=42, SOCK_DGRAM=2, protocol0；静态 libc 尾部 termios TCGETS 与 networking ioctl callsites 没有直接来自应用主链的调用，无理由扩大权限。保留已有专用 qipcrtr_socket base ioctl & allowx 0xc300-0xc305，只从 generic socket 的历史 grant 去掉 ioctl。socket-audit.py 按前述真实命令收敛，源码 diff 在本目录。仍须 BT 连接/重连/A2DP 与 modem/rmtfs 正常的实际回归，静态 libc 间接调用路径不作过度保证。无广谱 ioctl 放行。

## 传感器联合源策略

之前的 registry-seed 与 native SDSP access 两个独立候选，分别控制真实 RO factory registry→可信 tmpfs 条件发布、真实 sensors/chre 专用 SDSP节点+限定 xperm。真机 legacy sscrpcd domain0 ENOENT 且 SDSP root:root/0600 严格证实真正需要移植传输。新 seed-negative.cil 额外断言无 raw block IO、mount、sys_admin/dac capabilities、SDSP访问、其他 persist 内容写读、系统/音频就绪属性设置。源与 RAM 目标同为原厂 sensors_persist_file 标签，因而可信 source RO/norecovery、无 raw block open权限、校验及原子 rename 是禁止物理修改的关键护栏。

联合严格审计（graphics 源级狭化 + seed + SDSP + 各自 negative assertions）退出255，11项诊断与 graphics-only 完全逐字节相同 SHA 97942e538cc7496e186b32453c2051e0c4f35413ff4e938efa8848d6d4236a77；无新增断言失败。必须先合法解决所有14项，真实完整政策严格通过后，才谈 vendor部署；同时验证真实 boot init时序、只读 factory registry、SDSP IOCTL、传感器事件、音频、显示、充电USB和蓝牙回归。

### 最终联合严格审计结果（源级，仍不可部署）

精确 graphics 狭化 + 私有 socket xperm 狭化 + registry-seed + native SDSP + 双 negative assertions 的真正全量 strict secilc35 检查（没有 -N）退出255，只剩7项，全部是上表已有 use_memfd_prop/default_prop 属性条目。三个图形、四个 socket 断言已真正消除；传感器 seed/SDSP 两套新增规则及 negative assertions 没有新增错误。Socket 源 diff SHA 26ac0b17722781a7cf540339495e1dbc977eee6b9e27946f59f31dacad70b11c；联合诊断 log SHA 393af22d395f2ec497ef99acabd320c715d2021f8900df0eeb3ec1f1ca51e909。独立另一位 agent 只改 socket 3条规则，也验证原14项降到10项、socket offending 0，严格仍 rc255。所有验证针对本地 CIL 副本，输出 /dev/null；未产生或加载新的 device policy。不得登录设备重启或启动新传感器代码以跳过属性门槛。
