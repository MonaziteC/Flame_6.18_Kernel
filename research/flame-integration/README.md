# Flame 集成研发记录

遵循[研发与交付指南](../../DEVELOPMENT.md)。这里的源码检查不生成用户镜像。V29 真机结果尚未收到。V28 的 simpledrm TEST_ONLY 成功，qseecomd 仍退出，原厂合成器出现 SIGSEGV，未观测到 Zygote 或桌面。

## PixelOS 图形产品补丁

[flame-drm.patch](flame-drm.patch) 对应 [PixelOS floral 设备树 938cd7d](https://github.com/its-hecker/pixelos_android_device_google_coral/tree/938cd7d973142fa13514e3b763a2c1bb7267bbfd)，仅用于独立的 custom_flame 研发检出。补丁联动产品包、板级 Mesa 选项、图形属性、HAL 清单和 init。保留原生监听器与 StrongBox 等待。旧的 RAM 诊断流程会注入原厂 HWC 启动命令，不能用于验证替代图形产品。

从本仓库根目录执行以下源码检查。ANDROID_TOP 指向匹配的完整 PixelOS 工作区。检查脚本在临时副本中操作。

```sh
python3 research/flame-integration/check_profile.py "$ANDROID_TOP/device/google/coral"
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
