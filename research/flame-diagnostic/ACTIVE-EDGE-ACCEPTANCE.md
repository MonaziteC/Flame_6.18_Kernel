# Flame Active Edge（Elmyra）依赖审计与验收

基线：Flame_6.18_Kernel `d3a2606143a78fd0adade39747da7fc7f22304b2`；ACK_REF `3dd93d5f1d922d5aa97103f2322c46b724c62e17`。

## 结论

当前仍为红项，不能作为独立 Linux input 驱动恢复。Pixel 4 的挤压感知由 SLPI 传感器 DSP 上的 CHRE nanoapp 处理，正常路径是：侧边挤压传感器 → SLPI → CHRE nanoapp `elmyra` → FastRPC 主机 daemon → Context Hub HAL/framework → PixelOS 的 ElmyraService → 用户设置中的动作与振动反馈。侧边传感器的具体总线、地址与 GPIO 未被本次证据确定，不应凭猜测添加 DTS。不存在独立 Elmyra 本地 Kconfig 选项可直接开启；本次不产生内核补丁、不修改权限策略、启动流程或安全组件。

## 可复核的证据

* `d3a2606` 的 `configs/flame.config` L90–101 已启用 Qualcomm RPMSG、GLINK SMEM、Q6V5 PAS、FASTRPC 与 QRTR；`dts/sm8150-google-flame.dts` L1658–1661 已启用 `remoteproc_slpi` 并指定 `slpi.mdt`。该提交仓库没有 elmyra 专属驱动或 DTS。原始 ACK_REF 的 `sm8150.dtsi` L2175–2235 声明 SLPI remoteproc + `sdsp` FastRPC 子节点；其节点地址为 `0x02400000`。接手指南里已提出且之前独立编过的 0017 修复属于 3 号负责的 SLPI/传感器传输链，不能把共享源码树中已经修补的状态误认作稳态基线。3 号收到此依赖通知。
* [Google 原厂设备配置](https://android.googlesource.com/device/google/coral/+/refs/tags/android-platform-15.0.0_r22/BoardConfig-common.mk) 明确 CHRE 启用并加载到 sensorspd、使用 SDSP RPC；[Google CHRE host 实现](https://android.googlesource.com/platform/system/chre/+/ccb8cef5be7a68985f0ae9d53fb3cb8c8b3e82f9/host/msm/daemon/chre_daemon.cc) 确认 DSP 与主机之间使用 FastRPC。
* [用户参考 PixelOS17 设备树（固定提交 86de5f04）](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f04/device-common.mk) L165–180,217–219 打包 `chre_daemon_msm`，配置 `chre_daemon_load_into_sensorspd=true`，并打包 `android.hardware.contexthub-service.generic`、`ElmyraService`。这是参考 Coral ROM 配置的证据，并非用户当前 Flame vendor 已安装的证明。
* [参考 PixelOS17 vendor 配置（固定提交 fc4a5b6b）](https://github.com/its-hecker/pixelos_proprietary_vendor_google_coral/blob/fc4a5b6b/coral-vendor.mk) L364–365,374,416,1141 定义了 `/vendor/dsp/sdsp/elmyra.napp_header`、`/vendor/dsp/sdsp/elmyra.so`、`/vendor/dsp/sdsp/libchre_slpi_skel.so`、`/vendor/etc/chre/preloaded_nanoapps.json`、`libsdsprpc` 的打包。[预加载清单](https://github.com/its-hecker/pixelos_proprietary_vendor_google_coral/blob/fc4a5b6b/proprietary/vendor/etc/chre/preloaded_nanoapps.json) 明确 source_dir `/vendor/dsp/sdsp`、nanoapps 数组成员 `elmyra`。本次仅核对文件名和打包清单，不提取专有固件。
* [LineageOS ElmyraService](https://github.com/LineageOS/android_packages_apps_ElmyraService/tree/baab2beb) 明确支持 Pixel 4/4 XL，由 CHRE nanoapp 识别挤压，并由客户端完成正常动作。当前用户参考 PixelOS17 本身固定该客户端版本，无需另造内核事件或替换用户应用。

## 真机只读验证（由用户确认连接后的既有 ADB 执行）

先等待 3 号 SLPI/FastRPC 方案在稳态基线独立验证。以下查询不启动/停止服务、不改文件、不注入事件；仅需普通已授权 ADB，遇权限限制如实记录。

1. `adb shell ls -l /vendor/dsp/sdsp/elmyra.so /vendor/dsp/sdsp/elmyra.napp_header /vendor/dsp/sdsp/libchre_slpi_skel.so /vendor/etc/chre/preloaded_nanoapps.json`：核对现有参考所需文件确在当前 Flame vendor。不能因文件存在认定加载成功。
2. `adb shell service list | findstr /I contexthub`（Windows），`adb shell ps -A | findstr /I "chre contexthub sscrpcd"`：核对服务进程和 Context Hub 服务注册。进程存在不等于正常通信。
3. `adb shell dumpsys contexthub`：检查 Context Hub 列表和 nanoapp 是否加载；若输出无 hub 或无 Elmyra，下一级先核查 daemon/固件加载，而不是添加一个假 input 设备。参考板级配置服务名不必然等于当前运行服务，因此以实际输出为准。
4. `adb shell pm path org.protonaosp.elmyra`：只读核验参考客户端包。若无输出，再对照该 ROM 构建记录确认是否采用不同客户端；不能擅自安装替代品。
5. 设置 → 系统 → 手势 → Active Edge（或现有 ROM 的相同入口）；配置正常支持的动作。以真实挤压 10 次验证识别与动作稳定响应，然后禁用设置确认 10 次均不触发，再重新启用。若震动未工作，将识别/动作与震动反馈分别记录，后者另有 独立马达任务。记录正常闲置或屏幕关闭再唤醒时误触情况，完成冷启动回归。
6. 可用 `adb logcat -d -s CHRE ContextHubService Elmyra` 查看相关标签；无匹配不证明成功/失败。若已有用户态返回，留存错误阶段与原文，不扩大日志采集范围。

## 验收门槛和隔离

* SLPI/FastRPC 正常是必要而非充分条件；这项与 3 号共用前置，不独立重复修改。若固件与服务缺少或没有正确加载，记录在相应层，暂不把 Active Edge 标绿。
* 红→绿必须同时满足实际设备的 hub 可用、Elmyra nanoapp 已加载、原有设置入口的物理挤压稳定触发、关闭不触发、冷启无回归。驱动 probe、编译成功或有节点都不能替代功能验收。
* v29r8（eda2fbe）已核证配套 vendor 文件存在及 Context Hub 运行状态，见追加记录。实际物理挤压与电气参数尚未验证。本轮仅更新证据与验收，不改内核/用户态代码，不生成或替换镜像。

## v29r8（eda2fbe）实机证据：首个阻塞与下一阶段

用户于 2026-12-27 23:53 提供的新包只读诊断（不同于较早 v29/v16 历史日志）：四个 remoteproc 均为 running；`vendor.chre` stopped，`vendor.contexthub-default` running；`android.hardware.contexthub.IContextHub/default` 与 framework `contexthub` 已注册。配套 vendor 的 `elmyra.so`、`elmyra.napp_header`、`libchre_slpi_skel.so`、`preloaded_nanoapps.json` 和 Android 的 `ElmyraService.apk` 都真实存在。`dumpsys contexthub` 正常结束，但 hub、nanoapp、预加载列表均空；标准 FastRPC 节点存在，旧式节点缺少，传感器列表仍空。不是缺 APK/firmware 文件、HAL 未注册或缺独立输入节点。末尾 Android 过滤日志超时、kernel 过滤段无输出，因此当前 CHRE 退出首因和启动时间线尚未取得。

较早 v29 实机历史日志确认，当时 SLPI 首次固件加载失败（-2），CHRE 在 SLPI 可用前就启动并于约 0.345s 后退出；SLPI/FastRPC 直到 boot-completed 阶段才可用，后续还有 sensor-process fatal。历史 Elmyra Java 堆栈报空列表 `IndexOutOfBoundsException`，与固定客户端 [ElmyraService.kt#L82](https://github.com/LineageOS/android_packages_apps_ElmyraService/blob/baab2beb/src/org/protonaosp/elmyra/ElmyraService.kt#L82) 对首个 Context Hub 的访问完全吻合。历史启动时序不代表本次 v29r8；仅作为对照，亦不能据此推断其退出一定属于同一个错误。

### 公开代码核实

- [参考 PixelOS17 Flame 产品配置](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f04/flame/device.mk#L23-L24) 正式选择 `libsdsprpc`，不是猜测的其他 DSP 库；[共用产品配置](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f04/device-common.mk#L165-L180) 同时指定 sensorspd、daemon 与 generic Context Hub HAL。实际 ROM ELF 链接信息仍应独立核验，不以参考证据替代真实二进制。
- [PixelOS 当前 CHRE 固定源码 dc3929](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/Android.bp#L1421-L1459) 的 daemon 读取上述建置配置。其 [正常初始化](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/msm/daemon/fastrpc_daemon.cc#L53-L87) 按 sensorspd、时间同步、reverse monitor、CHRE 线程、最后加载预置 nanoapp 推进。这说明仅 `SLPI running` 或只看到文件不一定能启动 CHRE。
- [generic HAL 查询逻辑](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/hal_generic/common/hal_chre_socket_connection.cc#L56-L93) 短时等待 CHRE daemon/socket 与 hub 信息；[AIDL 代码](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/hal_generic/aidl/generic_context_hub_aidl.cc#L108-L135) 仅在实际得到 hub 响应时才填入列表，但调用可返回 OK。因此服务注册、ADB exit 0、空列表的组合并不矛盾。参考 HAL 的 VINTF 是 AIDL v5；实际 vendor 版本尚未读取，不能据此擅改 VINTF。
- [参考正常 daemon RC](https://github.com/PixelOS-AOSP/android_system_chre/blob/dc3929147750efdacc115da8356347d64f0e6305/host/msm/chre_daemon_msm.rc) 使用 late_start；无 oneshot。历史日志却将实际服务报告为 oneshot，需读取当前 RC 的服务定义和实际 remoteproc 启动时序，不能假定两者相同，也不尝试强启、重启或修改服务状态/权限。

### 最小新一轮只读采样（PowerShell）

仅采集正常 CHRE、实际 RC 的生命周期字段和已公开的板级启动事件，不读取其他应用数据，也不运行 daemon 或加载 nanoapp。

```powershell
adb logcat -b all -d -s CHRE ContextHubService ElmyraService Elmyra | Select-String 'sensorspd|time sync|reverse monitor|CHRE|hub daemon|hub info|elmyra'
adb logcat -b kernel -d -s init remoteproc0 | Select-String 'slpi|vendor\.chre|vendor\.contexthub-default|fastrpc'
adb shell cat /vendor/etc/init/chre_daemon_msm.rc | Select-String '^\s*(service|class|oneshot|disabled|restart_period)(\s|$)'
adb shell cat /vendor/etc/init/init.flame618.rc | Select-String '^\s*on |remoteproc.*/state'
adb shell dumpsys contexthub
```

若仅存历史/截断日志，冷启动下一轮正常由用户测试并立即采集上述只读结果；不强行启动失败服务。根据第一条明确错误分别处理正常 DSP transport/启动时序、daemon ABI、hub 协议或预加载文件错误。与 3 号共享 FastRPC 前置，避免修改 kernel 权限和接口来伪造功能。本轮既无直接用户态 ABI/时序修复证据，也没有独立假驱动的合理依据；暂不做功能性代码变更。绿项验收仍是实际 hub 枚举、成功加载 Elmyra、正常设置中真实挤压触发且关闭不触发。

