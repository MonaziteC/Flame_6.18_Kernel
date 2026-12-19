# Flame V18 接手报告

**状态：V18 有可复验的内核、图形和启动兼容性成果，尚无通过真机桌面验收的包。** 目标仍是在 Pixel 4（flame，不是 coral）以 ACK 6.18 启动 PixelOS 17，实际显示并操作 Android 桌面；不是让 Linux 控制台点亮，也不是只让 `sys.boot_completed` 变成 1。

## 从哪里接手

- V17 源码基线 `6058807f73a7225b49195cd7276b4e4c64db4e5d`；V18 本报告对应的源码基线 `84dbf76`，已按相同文件树归档为 GitHub 提交 `0087c9b`；本文的其它短哈希是原本地研发记录，不保证能从 GitHub 单独检出。内核是 ACK 6.18.39 `3dd93d5f1d922d5aa97103f2322c46b724c62e17`，不等于 Google 原厂 Android 13 的 4.14 基线。公开的 [原厂和其他系统对照](flame-v18-public-baselines.md) 不证明 Flame 跑通 6.18。
- V17 的临时引导使用现有 Android 分区与独立临时数据，观察到 Android init/服务启动阶段；旧 QTI HWC 出现崩溃，没有可用回溯确定具体指令，未看到可操作桌面。TEE/StrongBox 就绪和 HWC 是两条独立门禁，不能从其中一条的失败推断另一条的根因。
- 仓库的 [probe 工作流](../.github/workflows/probe.yml) 取固定旧内核制品，并用合成分区做 ARM64 QEMU 冒烟。该工作流的成功也不意味着已编入实验图形内核补丁、包含完整的 PixelOS 用户态或得到可正式安装的镜像。不要把 workflow 的 artifact 名当成发布结论。

## 分支与 USB 方案

GitHub `develop` 另一路已经推进到 [`1c52f07`](https://github.com/MonaziteC/Flame_6.18_Kernel/commit/1c52f07d821fbf0e4460086747ba546dadc3116a)，与本报告的代码同出 `6058807`，不是本报告分支的下游。请从研究交接分支接续，**不要覆盖或强推 `develop`**。先只合并独立的图形研究，`probe` 与其工作流有重叠，USB 需要单独审查：

- `develop` 路线在 Android init 接管后继续保留工程 CDC；打开 DTR 后才发过滤后的内核消息。其 ARM64 QEMU `dummy_hcd`/CDC fixture 定义了往返验收，不涉及 Android USB 真机接管或 HOME。
- 研究交接路线则在交给 Android 前解除临时 CDC，由 Android 正常管理 USB；如果正常授权的 ADB 可用，只读采集同一次启动的少量状态字段，并将重启后的相关记录与实时观测分开。ADB 尚未起来时它不提供连续的早期串流。

不要把两个 USB 所有权方案直接拼成一个默认启动路径。保留 CDC 作为独立工程诊断选项，产品接续优先验证 Android USB 正常接管；在决定合并前分别做两条路径的正反验证，尤其是迟连接和重启后的串流/记录关联。虚拟往返和宿主回归都不等于真机 USB 验证。

## 三条线的进展与证据

| 方向 | 已实现并验证 | 暂未证明 |
| --- | --- | --- |
| KMS / 内核与物理显示 | `dcda844`、`dab8c81`、`45eee17`、`aad5bcd`。确认为 Android RGBA_8888 对应的线性 DRM ABGR8888 缺口；实验补丁为 simpledrm 的 XRGB/ARGB 扫描缓冲复用内核通道转换，ARM64 编过三个相关对象，x86 QEMU KUnit **18 项、80 个叶用例全过**。真实 QEMU ioctls 在 VGEM → simpledrm 两个 DRM 设备间完成 PRIME、线性 ADDFB2、原子 TEST_ONLY/提交，拒绝显式压缩格式；真实 acquire/release fence 控制前后两帧可见像素，QMP 读回通过。Flame 原生面板后备驱动单独编出 ARM64 模块，只做了构建/符号兼容验证。 | QEMU 不是 A6xx：不知道 MSM GEM 的 cache/CPU 映射与 DMA-BUF、真实面板刷新和合成是否通过。不要在默认 DT 上直接启用 MDSS、优先保持 simpledrm 路线。 |
| Android 17 图形用户态 | `1e09949`、`4aba911`、`72f83b6`、`97f16c9`、`31a1376`、`84dbf76`。Composer 按真实 KMS 驱动名选 simpledrm，不把 MSM render 节点当显示设备；minigbm 关闭压缩时仍按真实需求分配线性缓冲，显式只给非线性 modifier 则返回错误。两组 host 回归各 **9** 项通过，已链接真实 ARM64 Bionic GBM。另有独立 Mesa NDK EGL/GLES 链接验证、**102 个** Android 17 冻结 AIDL ARM64 编译单元及 **15 个** Mapper 4 兼容绑定源文件。已对固定版本真实 `custom_flame` 树验证三补丁的产品集成，改图形的包、属性、VINTF 和启动项，不改其余服务准入。 | GBM、NDK EGL/GLES、AIDL 对象和 HIDL 生成物都不是可部署的 HAL。没有编出正式 Mapper5、allocator 和 Composer APEX，也没有完整 Android 产品 VINTF、真实 mapper metadata、SurfaceFlinger/HOME 合成。 |
| Android 启动 / 安全服务兼容 | `e857dae`、`59d50ef`、`0731ce6`、`33e6a3c`、`c54a846`、`7393014`、`f12f59b`、`b525832`。第一阶段 USB 在交给 Android 前退出；同次启动的可见状态与保留记录分别核对，缺证据记 `unknown`。打包门禁检查实际 DTB、SPI/DMA 提供者模块和 USB/pstore 配置，GENI 回归验证真实描述符位。只读审计已区分旧 Android listener ABI 和 ACK 当前接口，普通 DMA-BUF 边界/生命周期助手通过宿主回归并编出 ARM64 对象；StrongBox 同产品依赖审计有阳性/阴性合成 fixture。保留原有 SELinux、AVB、TEE/StrongBox 等待和失败语义。 | 没有完成或启用兼容 QSEECom 驱动；没有真实 listener、TEE 或 StrongBox 注册/就绪的正证据。声明、进程存在、静态库闭包和 DMA-BUF 助手都不是它们已可用的证明。SPI 打包/宿主测试不能证明真机通信，保留日志也不保证在每次异常后都可取得。 |

## 复现入口

- **图形内核和 QEMU**：[补丁、KUnit 和 ARM64 编译](graphics/README.md)，[跨设备 PRIME、fence、显示像素复现](graphics/VGEM-SIMPLEDRM-QEMU.md)。用精确 ACK 和各自独立输出目录；后者是工程台架，不是给用户运行的测试包。
- **Android 17 图形**：[源码补丁和 host 回归](graphics/android17-split/README.md)、[Mesa 隔离 Bionic 链接](flame-v18-mesa-ndk.md)、[AIDL/HIDL 与 Soong 边界](graphics/android17-split/AIDL-SOONG.md)。[真实 Flame 产品入口](graphics/android17-split/flame-product/README.md) 指定 PixelOS Seventeen manifest `f6569165`、Floral manifest `78114cf3`、共享设备树 `938cd7d9`、Flame vendor `8f1ff4f6`、AOSP `android-17.0.0_r1` 图形项目、Mesa 26.1.0 源码，入口为 `flame-targets.sh apply|verify|build`。完成一次实际构建后保留其解析源锁和三份补丁；不能把其他板的 vendor 预编译产物当 Flame。
- **启动诊断与兼容性**：从仓库执行 `python3 probe/test_usb_capture.py` 和 `python3 probe/qseecom-preflight/test-range.py` 可复验两组宿主逻辑。待有完整同版本 `PRODUCT_OUT` 后，按 [StrongBox 部署闭包](../probe/STRONGBOX-DEPLOYMENT.md) 运行 `python3 probe/check-strongbox-closure.py "$PRODUCT_OUT"`；另见 [只读注册观测](../probe/hidl-observe/README.md) 与 [打包前置检查](../probe/pack.sh)。不把不同 Android 构建的分区混在一起补依赖。

## QSEECom：已试过的两条候选

- **原厂 B2（4.14.276）**是 SM8150 行为基准。原样 ARM64 Kbuild 缺 `linux/msm_ion.h`；补齐同一官方提交的 19 个依赖文件后，仍有 102 条编译诊断（含连带错误），涉及旧 ION/DMA 缓存与映射、已移除的 32 位兼容入口及内核 API 变更。没有生成主对象，不是 modpost 失败。
- **OnePlus 厂商 6.12.58**保留真正的 Android `/dev/qseecom` 和旧 32 位 ABI，是源码候选，不是应替换的内核底座。原样源码在固定 ACK 6.18 遇到厂商头文件缺口；补入同源真实头文件并做三处等语义的计时器 API 改名后，主驱动和兼容层均编出 AArch64 对象并完成预链接。严格 modpost 两次都拒绝生成模块：缺 1 个 SCM 和 7 个 QTEE 共享内存提供者；另有 3 个所有权接口未启用真实实现，不计入链接报错。没有可加载的 `.ko`。
- **不能只凑符号。** 固定 ACK 的同名 SCM 实现不支持原版 Android listener；在新 SoC 厂商树找到同名实现不代表其支持 SM8150。[上游记录](https://github.com/torvalds/linux/commit/55751d3e9e96d5d64dc6ebb5bbdf70f45098f279)证明通用内存桥接曾令 SM8150-HDK 复位，不能绕开禁用条件。保留 6.18 的板级底座，B2 作行为参考、厂商 6.12 作候选；没有已验证、保留原保护的后端就不交付替代件。

## 当前阻塞及下一步

1. **先拿到真实可构建的 Flame 产品树。** 当前隔离环境已成功生成真正的 Soong host 程序，但标准 `m nothing` 和三项定向目标都在初始化 UNIX socket 时被拒，连产品图还没走到；同时也缺完整构建所需的空间。这不是 HAL 编译错误。换获准且有正常本地 UNIX socket 的 Linux 构建环境，按 [Android 官方要求](https://source.android.com/docs/setup/start/requirements) 预留约 400 GB，用前述脚本先跑通 `m nothing`，再出真实 ARM64 allocator、Mapper5、Composer Vendor APEX、MSM Freedreno Mesa，保留解析源锁、日志及输出 SHA-256。不要关闭 interposer，不要靠伪造节点、空实现或 NDK stub 通过。
2. **并行补齐原 Android 用户态的启动兼容性。** 对同源的完整 Flame 输出核对安全服务 ELF/依赖与实际启动所用版本；复验 SPI 模块打包和 read-only 状态观测。需在获准真机验证时确认真实 listener 就绪、所需服务确实注册且原等待正常结束；未知保留未知，不能伪造属性、取消等待或改变 SELinux/AVB。
3. **实际合成前先过真实图形门禁。** 用完整产品做 VINTF、APEX 签名、Mapper VTS 和动态链接闭包，核查剩余旧 QTI 图形客户端及独立色彩就绪流程。然后在获准的 Flame 工程验证中，用 MSM GPU 生成非受保护的 LINEAR buffer，核对真实 FD/stride/format、PRIME、原子提交、连续帧 fence 和物理颜色；若 split 明确失败，再按具体原因评估 MDSS 面板后备，不能从模块编译推导能亮屏。
4. **最后才认定 V18 能进桌面。** 同次启动、SELinux Enforcing、关键服务真实就绪、SurfaceFlinger 的 Binder 可用并持续运行、启动动画正常交接、`sys.boot_completed=1`、真实 HOME 已 resumed 且有焦点、物理屏幕可交互并能连续更新。缺任何一条就继续记为工程验证，不能发为可启动发布。内核对象、面板模块、QEMU 结果、诊断 kit、接口归档、单个图形库都不能拿来替代这个验收。
