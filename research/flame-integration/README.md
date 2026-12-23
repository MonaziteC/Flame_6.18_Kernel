# Flame 集成研发记录

遵循[研发与交付指南](../../DEVELOPMENT.md)。这里的源码检查不生成用户镜像。见下方 V29 真机基线。

## PixelOS 图形产品补丁

[flame-drm.patch](flame-drm.patch) 对应 [PixelOS floral 设备树 938cd7d](https://github.com/its-hecker/pixelos_android_device_google_coral/tree/938cd7d973142fa13514e3b763a2c1bb7267bbfd)，仅用于独立的 custom_flame 研发检出。补丁联动产品包、板级 Mesa 选项、图形属性、HAL 清单和 init。保留原生监听器与 StrongBox 等待。内部 RAM 启动流程已停止额外注入旧 QTI 服务。实际服务仍取决于安装的产品镜像。

从本仓库根目录执行以下源码检查。ANDROID_TOP 指向匹配的完整 PixelOS 工作区。检查脚本在临时副本中操作。

```sh
python3 research/flame-integration/check_profile.py "$ANDROID_TOP/device/google/coral" "$ANDROID_TOP/vendor/google/flame"
```

在专用研发检出应用补丁，使用匹配的产品构建流程编译完整系统。按[图形集成记录](../graphics/README.md)检查实际模块名、Mesa 构建变量、DRM composer APEX、VINTF 片段、签名和链接依赖。必须核对私有 QTI 显示客户端、旧 vendor blobs 和双 DRM 设备选择，验证 MSM 渲染至 simpledrm 的线性缓冲与栅栏路径。缺少完整产品构建时以上均未证实。用已有的 audit_flame_graphics.py 检查解包后的 PRODUCT_OUT。

## 硬件密钥测试

将 keystore 目录纳入独立测试源码树，通过 Soong 构建 FlameHardwareKeyTest。仅在授权的工程机测试环境运行 atest FlameHardwareKeyTest，保留分项结果。测试对 TEE 与 StrongBox 分别使用应用私有、随机命名的临时 EC 密钥，核对硬件安全级别并完成签名、验签、删除和重新查询。测试不能代替 Citadel 驱动、加密数据解锁或整机验收。CI 仅编译 Java 源码。

## 本地证据复核

```sh
python3 research/flame-integration/review.py --template > "$PRIVATE_RUN/report.json"
python3 research/flame-integration/review.py "$PRIVATE_RUN/report.json"
```

PRIVATE_RUN 为仓库外私有目录。填写同一构建的提交、构建标识、实际部署的五类产物和重启前后两次独立启动的 UUID、每项观察、结论、相对文件路径与 SHA-256。合并镜像应记录解包后的对应组件。检查程序核对完整性与文件摘要，不能鉴定真机来源、验证日志内容或代替审核者判断。不得将测试夹具、空白报告或内部诊断结果用于放行。未经人工核实保持未交付。

## V29 真机基线与内部修正

诊断源码 a0ffe8df654e13e07b020e226634ebd0222aa166，flame RAM 启动，174 帧，末帧 179 秒。日志没有提供可独立核对的系统指纹、构建提交或整套产物摘要，不用于正式验收。

- SSD 打开成功，qseecomd 仅记录一次启动，进入 late-fs。第 39 秒观测到 wait_for_strongbox，未见退出。默认 Keymaster 累计启动 35 次，末次退出标记为 SIGABRT。未观测到 Zygote 或 system_server。不能仅凭等待程序名判定 Titan M 故障。
- qseecomd 打开 /dev/qseecom 返回 EACCES，字符设备权限检查失败，驱动 open 计数为零。wake_lock 也返回 EACCES。未证明 Keymaster 的崩溃由此引起。仅给原厂 qseecomd 服务补充 wakelock 和设备规则已有的 drmrpc 组。Android 冷启动按 ueventd 规则创建字符节点，去除早期 root-only 占位。保留安装的节点权限和 SELinux 策略。需验证守护进程降权后的实际组、驱动 open/ioctl 和默认 Keymaster 的独立错误。
- show=6、showerr=0、restoreerr=0。CPU 色条提交、栅栏、原画面恢复成功，视频输出未获目视确认。HWC 收到 SIGSEGV，SurfaceFlinger 收到 SIGKILL。
- [vendor 配套补丁](flame-vendor-drm.patch) 适用于 [flame vendor 8f1ff4f](https://github.com/its-hecker/pixelos-flame-vendor/tree/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4)。在独立研发检出配合上方设备树补丁使用。仅去掉 14 个旧图形入口和关联包的显式选择，保留 QSEECom、Keymaster、Citadel 和共用库。尚需完整产品构建确认传递依赖与运行时图形设备选择。

## Android 图形功能检查

[FlameGraphicsTest](gpu/README.md) 验证应用窗口 GLES 3 着色器及多帧回读，并检查 Vulkan 着色器绘制、同步和回读，以及 Android 硬件缓冲区的 EGL 导入、栅栏和逐行读回。主机使用 Mesa CPU 驱动验证着色器和传输逻辑，不能用于设备验收。仍需真机验证 Vulkan 绘制、交换链、物理输出、触控和桌面稳定性。

## PixelOS 用户空间构建与 ABI 复核

在四个目标仓库均干净、版本匹配的独立产品源码树中执行。GLSLC 指向 NDK 的 shader-tools/linux-x86_64/glslc。准备步骤只执行一次，后续增量构建直接运行第二条命令。更改着色器或测试源码后需在新检出重新准备。RELEASE_CONFIG 取该 PixelOS 源码树定义的 release 配置。脚本检查四个仓库的固定基线和补丁状态，再调用 Soong 编译两套 Keymaster 和图形模块、四个用户空间镜像及 check-vintf-all。最后核查 PRODUCT_OUT 的厂商依赖和图形组件。已有文件可能影响增量结果，正式复核使用独立的输出目录。

```sh
python3 research/flame-integration/prepare_product.py "$ANDROID_TOP" "$GLSLC"
bash research/flame-integration/build_userspace.sh "$ANDROID_TOP" "$RELEASE_CONFIG"
```

该流程只处理用户空间。原厂 BoardConfig 的内核仍指向 kernel/google/msm-4.14，init.insmod.flame.cfg 也引用旧模块。不得把原厂 boot、dtbo、模块或模块就绪属性当成 6.18 兼容证据。需另行完成 ACK 内核、设备树、ramdisk 与模块集成。产品矩阵要求 com.google.hardware.pixel.display.IDisplay/default，需查验它的实际提供方，不能用标准 Composer 代替该声明。

CI 使用 readelf 检查固定 vendor 的 64 位服务及两种位宽的相关库，不执行供应商二进制。默认 Keymaster 经 libqtikeymaster4、libkeymasterdeviceutils 使用 libQSEEComAPI 和 libion。StrongBox 依赖 Citadel 实现及代理。保留旧 QTI 客户端所需的私有句柄编译选项，尤其是 gralloc_handle_has_reserved_size。它不保证 minigbm 缓冲可以直接传给旧私有接口。libsecureui、sensors.ssc 和 lib_aion_buffer 仍需在实际系统验证。依赖检查仅覆盖选定的直接链接和安装位置，不能证明动态加载、命名空间、服务注册或硬件功能正常。

### ION 文件描述符模式

准备流程会对 system/memory/libion 应用 [flame-ion.patch](flame-ion.patch)。参考实现为 [PixelOS libion abd899d](https://github.com/PixelOS-AOSP/android_system_memory_libion/tree/abd899da1a42064c66067bc84f427bf27edd81f9)，须核对实际 PixelOS 检出。设备选择 legacy_impl 时，ion_open 请求只读描述符，当前 Flame 驱动在分配时检查 FMODE_WRITE。补丁仅使 vendor 变体请求读写，权限不足时保留只读查询能力。驱动、节点权限、SELinux、堆选择和大小限制不变。没有写权限的调用方仍无法分配。旧 RAM 包使用手机已有的 vendor，不会自动带入此改动。

check_ion.sh 编译真实参考库，直接编译仓库驱动的 ion_request 和堆描述符，用主机模型模拟打开设备、内核拷贝、DMA 后端和安装文件描述符，复现原版的 EACCES 并检查 vendor 修正、非 vendor 行为、拒绝写入和错误堆标志。模型未在内核中运行完整驱动或安全服务。尚需核实设备使用的 libion 版本、实际打开模式和分配结果。不能仅凭这个冲突归因 Keymaster 的 SIGABRT。

## 组合构建检查范围

prepare_product.py 将四份补丁和两个工程测试模块放到同一棵独立产品树。检查未通过时停止，应用中途失败时逆序撤销本次已应用的补丁。测试模块单独编译，不加入 PRODUCT_PACKAGES。CI 在固定源码子集上复现整套准备流程，并检查第四个仓库有改动时前三个仓库保持原样。GNU Make 仅展开本地配置，省略外部继承，完整 Soong、VINTF 及实际安装内容仍以产品构建结果为准。

build_ion.sh 用 NDK API 29 编译两种 ARM 架构的修正前后库，以 NDK 日志接口适配平台 ALOGE。检查 13 个导出函数及原厂库引用的 ion_* 符号。编译结果仅供 ABI 检查，不替换产品库。部署仍需正确的 Soong vendor 变体、链接命名空间和 SELinux 权限。

## MSM 输出到 simpledrm

[独立组件构建](../graphics/standalone/README.md)使用 PixelOS 17 对应的 minigbm、libdrm 和 DRM Composer 源码。Flame 专用检出会把 [flame-scanout.patch](flame-scanout.patch) 应用到 external/minigbm，限制 MSM 自动选择布局时可供 BO_USE_SCANOUT 使用的格式组合。即使分配器进程未读到 vendor.minigbm.debug，UBWC 也不应出现在这一类 RGB 显示缓冲区上。保留原有 nocompression 配置。显式 modifier 请求、外部导入、受保护缓冲和其他设备仍按各自接口处理。不得将压缩缓冲重新标记为线性。

对应内核补丁在原生 XRGB8888 或 ARGB8888 的 simpledrm 目标上接受线性 ABGR8888 和 XBGR8888。行转换交换红蓝并写入不透明 alpha。此路径服务于引导帧缓冲，原生面板接管、刷新率切换和 GPU 到屏幕的端到端显示仍待验证。
