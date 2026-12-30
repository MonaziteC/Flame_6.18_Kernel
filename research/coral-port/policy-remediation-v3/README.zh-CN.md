# F15d 实际传感器 SELinux 门禁：严格策略 0 错误，源级候选，未部署

只研究 Pixel 4 Flame 的 SSC 传感器/CHRE。基于实际原始 F15d 与独立相机 F15d-Camera；不改系统、bootloader handoff、prepare、音频驱动、相机候选或实际设备。保持 SELinux Enforcing，保持物理 persist 只读。真实 sensor/HAL/CHRE 尚无实机正常证据。

## 实际原始文件与独立相机候选

用户原 RAR SHA256 `57ac50098b76008ce9b920cbf47110b1600cbb96849f8f5a326bf5fe466fec94`，之前在独立只读完整 ext4 inode/content/xattr inventory 得出 raw SHA `deecd2e72a689433c8e6b3a291fd91e854da2b286197ce69b793899a0963e589`（3270 paths）。独立相机镜像 SHA `3cb73fba55a3bcfc96c9076eab81bc70775b50fe350e0e9f824c5a2b143a69f3`（3288 paths），本次再次实际计算 RAR 和该相机镜像哈希，以已有完整原始/相机清单并在相机镜像只读直接取出内容核对下列相关文件 SHA 一致。原始 RAR 保持不变。无复制或发放厂商文件。

| 两个候选共同路径 | SHA256 |
|---|---|
| `/vendor/build.prop` | `1ad56eff6942d5c5e7b5bd9ec1301eae7428d1b96e489aa1ac6954dcc55490ff` |
| `/vendor/etc/init/flame_memfd.rc` | `65f8a1b73609d25a9a67990bbfd38c8ad8a10e30994afe8697712294a21004ad` |
| `/vendor/etc/selinux/vendor_sepolicy.cil` | `5caaf89425af5d550d19e1f1b7f40f70923b5f15f60afdac20c6ad8d018f7cdc` |
| `/vendor/etc/selinux/vendor_property_contexts` | `a74deb9dda12d58e9df936ebb559ae7102001beae66853a648432679767b3ee6` |
| `/vendor/etc/selinux/vendor_file_contexts` | `1f4f474cda4634e83b166e1fa6cde6bc091555567c33e6d35d20211637e2b658` |
| `/vendor/etc/init/init.flame618.rc` | `4e22e446af152be31b8026dba70c429a20c4efb831d8002c2228c09169ea7812` |
| `/vendor/etc/init/init.flame-audio-persist.rc` | `82cb18ca34725b2a7743e0b6ca6eb6f03f628e86828e496fe59dee58c53e7b95` |
| `/vendor/bin/flame_audio_persist_check` | `4a0a40c3c7b3e16ee908536344ebbe4d76bd6024c49f82f4c82066081eb29891` |
| `/vendor/etc/init/vendor.sensors.sscrpcd.rc` | `229f1998520806f079318a0053ee125f24c23746ad0704e2dfd525f59b62d701` |
| `/vendor/lib/libcutils.so` | `b78543b0445b73acdc4f720bd51ad497cb33cb6e6e8a68c2a5ea299451d352c5` |
| `/vendor/lib64/libcutils.so` | `ad974b626a041e65c09433f7699470ae2bdcdeba0fbb03932dcde433185db572` |
| `/vendor/etc/ueventd.rc` | `cf3b276c438a51c44fc1806a5f0f959f422c45784f264e73a3bb591888c73843` |

Vendor policy SHA 与先前真机 CIL 哈希一致，10个完整 split CIL 均为先前真机核对的 mapping202604、policy35。两个真正 F15d 与先前 reconstructed F15 的 `init.flame618.rc` 不同，这次不得把后者覆盖真正原件。

## 原生 Rust ashmem 与合法属性路径

新原生 ACK Rust ashmem 启动实机证据：Enforcing、普通 shell uid2000、sys.use_memfd=true、ro.vendor.api_level=29、ro.board.api_level=202604、ro.product.first_api_level=29、SDK37。通过原生 bootUUID ashmem 节点两个 ABI 各65项真实 ioctl/pin/name/protection/mmap 等验证，0失败；memfd分配及跨ABI 双向交接依然正常，raw `/dev/ashmem` EACCES 为合法权限边界。尚未通过取消旧 setter 后的实际 HAL/FMQ/其他消费者回归。

真实两份 F15d libcutils ELF 哈希与既往已反汇编实现一致（ARM64 use_memfd 0xef38，判断段 0xef98..0xf0d0；ARM32 Thumb 0x9c85，判断段 0x9ccc..0x9db2）。首先读 `sys.use_memfd`（false default），若 false 仅当存在 memfd_class、vendor API >=202604 且 target SDK>36 时自动选择 memfd。实际 vendor API29 不满足自动 fallback；新内核已经有实际 boot UUID ashmem 驱动。去掉厂商越权强制 setter 后，若平台自身设置 memfd=true 则仍走合法 memfd；否则选择原生 UUID ashmem。**不伪造 vendor API，不改 system init，不重标平台属性，不放宽 SELinux。** 保留两现有合法 ABI。

实际 F15d `flame_memfd.rc` 恰含 early-init/post-fs 两次 vendor `setprop sys.use_memfd true`；`remove-vendor-memfd-setter.diff` 删除这两条 action，保留说明注释，不加其他 setter 或系统动作。`property-only.diff` 只删三条严格禁止的原有 allow（vendor_init→use_memfd_prop set；default_prop set/read,getattr,map,open）；合法具体属性读和 system_prop/exported_system_prop 既有权限不动。

逐个只读核对真实 F15d 与相机镜像非相机 RC 文件；PixelOS `android_system_sepolicy` `seventeen-qpr2` commit `b74a4440f9232ecd8783279f93eed3d554c4249e` 的 platform `private/property_contexts` [源码](https://github.com/PixelOS-AOSP/android_system_sepolicy/blob/b74a4440f9232ecd8783279f93eed3d554c4249e/private/property_contexts) 配合实际 vendor contexts：82唯一字面 setter、204 build.prop 键，0 unmatched/default_prop，唯一 use_memfd setter即两次 RC。`persist.sys.disable_rescue` 参考最长前缀 `persist.sys.`→`system_prop`；无 vendor 重定义，保留原值和其已有合法类型权限。等设备方便时实机 `getprop -Z persist.sys.disable_rescue` 验证实际 runtime type；当前不是将源码参考冒作 live property info。

139 项实际合并政策 AV（前一现有 host reference vs 新严格 base）：6项变化全为必须取消的原违法权限 YES→NO；17域 UUID ashmem 六项合法权限以及 raw ashmem 针对旧 SDK 例外的119项矩阵不变。system_prop/exported_system_prop 具体权限全部不变。既有 vendor 合法 `allow domain ashmem_libcutils_device_202604 chr_file open` 仍保留，不为 raw 设备增加任何权限。`property-av-matrix.txt` 仅类型/权限结果，无用户日志。

## 完整严格政策

原始真实10个 CIL 如 v2 evidence；使用已审核 v2 `graphics-audit.py` / `socket-audit.py` 逐级把真实 vendor policy 转为 graphics-socket SHA `cc19dd880bd3ed6a51da12b423a9bf8de94bbccb245a56938e54c32edc922393`。再用 `property-audit.py cil` 三规则收敛，输出严格基础CIL SHA `0b0a100bb9e2d0a68100342cb6ff9403f7bc824302ed82530e5f5a140d62a302`。

实编 `secilc35 -m -M true -G -c 35`（从未用 -N）完整精确10 split CIL：14历史 neverallow/neverallowx→0，base_rc=0，诊断日志0字节。追加真实 registry seed CIL、native SDSP CIL及各自独立 negative assertions，joint_rc=0，诊断日志0字节。已在私有临时host编出的政策数据库用于AV验证，禁止放进源码交付、刷入或公开原厂 CIL/策略二进制。新的 registry readiness 复用现合法已编译类型，未增加权限。

## 真正 F15d 时序与安全 readiness

真实 `init.flame618.rc` 四DSP启动在 `on property:sys.boot_completed=1`，并非 reconstructed F15 `post-fs-data`；原四DSP次序不改。真机 platform init `post-fs` 早于 `late-fs`、`class_start early_hal`；源 registry seed仍可在 post-fs 把实际原厂 registry 读入RAM，但 native listener/consumer要等真正 SLPI、SSC service；避免 startup 缓存空匹配。旧 sscrpcd 为 early_hal，sensors.qti 为 core，multiHAL 为 hal，CHRE late_start。实际 F15d audio mount verifier SHA 与源码 F6 evidence一致，`inventory()` 接受唯一 canonical RO ext4 和其唯一 RO `/audio` bind；只有 `!st.src` 才发 mount请求，若 source 已经存在则原始校验+正常`bind`/`verify`继续。其服务 gate在 boot_completed，sensor hook不会另挂源或改音频时序，原始 block RO 证明与 tmpfs 守卫仍完整保留。

`registry-readiness.diff` 基于原已存放的 source-only seed。只有明确每次 RAM cmdline opt-in && Flame vendor 才执行 post-fs RC，先初始化独立非持久 `vendor.flame.sensor.registry_ready=0`。guard 和 seed 原有 GPT/只读盘、唯一源mount/可信 tmpfs、SELinux Enforcing、不暴露其它标定/设备路径护栏不动。每个安全文件完整字节比对后，fchown/fchmod 后重新 fstat+label+mode+owner 验证；单一 RENAME_NOREPLACE 原子发布全部已完整的RAM目录；重新 no-follow/no-XDEV 打开已发布路径，比较原先 staging inode/device/实际 root dir元数据，只有全部成功才由受限 seed 域 set ready=1。不存在就绪时不启动新listener；失败不重试覆盖、无部分文件发布、无分区写。20 host source fixtures（含文件/目录权限/所有权检查），19 mount fixtures，NDK r28c ARM64 -Werror 都通过。实际物理 persist 标签/所有者、stock HAL 发现仍需验收。已知 exact vendor CIL 有 `/devices/platform/soc/5c00000.remoteproc/remoteproc/remoteproc0/{name,state}` sysfs_ssr 精确 genfscon；不可借泛sysfs权限，若真机canonical不同应fail closed。

## 下一步与不部署声明

整体 strict gate 已解除此前继承14错问题；尚需最终 registry+native FastRPC＋独立 readiness gate 联合复核，然后独立 vendor source 变更；真实设备验证: 先原生 Rust ashmem 冷启动及实际普通应用/HAL/FMQ，保护原显示/USB/BT/充电/振动/四DSP路径（不扩大本任务音频修复），再单一 opt-in registry copy、唯一 persist RO 源、实际SSC名录、真实传感器数据事件，最后 CHRE/nanoapp；雷达为独立验收。任何步骤有异常停止新增传感器动作，不声称真机功能已完成。

## 最终独立交叉复核（已完成）

Radio gate 的冻结 source `ssc-gate.cil` SHA `a7118f3b1ab16232ba20e28b5c170ae7a298119a60f7fb5b441e2b9e336af0cd`，`gate-negative.cil` SHA `761466e71506291d5123283f1bf332ecd37ee21041b65b951c801de7a96f80ec`。用 `strict-final.sh` 在 exact10 split CIL 下同时加入 registry seed v2、native SDSP、gate及 seed/SDSP/gate/property 四组独立 negative assertions。`FULL_EXIT=0`；所有9个其余 CIL SHA检查 OK，reviewed vendor hash单独锁定，最终 `STRICT_ALL_ASSERTIONS_ENABLED_PASS`。没有 -N，没有平台或厂商 neverallow 绕过。公开安全摘要 `full-strict.log` SHA `8f949dca5ade7c28f107c773480f3689a6029e0ef10a2f74e2e527d5c1b015fc`。Radio 自己另外完整 strict0，两次独立通过。不是实机验证。

Final full policy 独立重跑三个矩阵：
- `full-property-av-matrix.txt` SHA `078b682eac20d002d1229636aab4c606f2ef1abc3c9ef45db8653f333c13cb76`，139权限同 base strict；只有6个规定不许的历史属性权限从YES→NO，17域UUID/raw ashmem矩阵全部不变。
- `full-graphics-av-matrix.txt` SHA `660c755cf744b657d9ee31f680c7e9450fd132c2b95c32b9c00d1a050c4a2d66`，657权限仅原本违法 isolated_app 的9项收窄，其余相同。
- `gate-av-matrix.txt` SHA `21e949911f7817343dc91a5e1cb7053d374d56cca5f68b0fd534a6e5e6b3517b`，10原有域的80 generic/legacy sysfs AV不变；vendor_init 原 state write保留；旧 audio verifier 对原 sysfs_ssr不变，新专用type不给原generic所无的权限；gate能读两leaf、仅指定本地QRTR socket create/bind/read/write/getattr、合法布尔ready；不能读整个generic sysfs或旧SSR、写leaf、访问SDSP/heap/raw persist、注册registry_ready、使用QRTR ioctl/connect等。其它域不能设置新gate的ssc_ready。

关键 runtime 限制：radio gate 选 source-derived `/soc@0/.../remoteproc0/{name,state}` 两个 exact genfscon leaf，而旧 vendor `/soc/...` 标签完全保持。真实 symlink canonical 尚未在设备直接确认；若现设备实际走 legacy `/soc/`，新gate将安全停止，不能伪造路径或随意扩大授权。当前 radio RC template `vendor.sensors` 是只在明确配对 opt-in 的专门实验 vendor 中替换的 disabled/oneshot 服务，不是默认普通F15d可用镜像；不得声称 opt-in 未打开时旧listener仍会正常启动。需要真实设备 boot + property + SSC event/HAL/FMQueue/回归确认后考虑集成。没有生产/vendor policy binary，没有设备授权变化。

源交付仅取 `SHA256SUMS.source-only` 中明确列出的文件。包括 exact F15d 直接源差分 `exact-F15d-strict-contraction.diff` SHA `624b9230c5d2012b10f788030c19425b636326b59428e3b777bbe8e877fea37f`，其余 small authored scripts/CIL fragments/tests/deltas；**严禁复制整个工作目录**（临时实际厂商 CIL 与 host编出的本地政策库仅用于审计，禁止部署或发布）。
