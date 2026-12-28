# Flame R14 原生 NT37280 AOD 配套试验

此包实现真实 LP1 Doze，不是降低普通亮度或伪造能力。已离线完整编译链接、静态 ABI 校验、单元测试；未在真机验证显示效果，暂不支持 DOZE_SUSPEND/LP2，不宣称待机功耗已达原厂水平。

## 内核与 HWC 必须配套

- 内核：R14-nt37280-atomic-doze.patch 是针对已有 NT37280 6.18 集成树的嵌套驱动补丁。CONFIG_DRM_PANEL_LG_NT37280_FLAME_AOD 在 Kconfig 默认关闭；仅本配套 R14 工程构建在 configs/flame.config 显式置 y。不改 DTB、probe/handoff9.h、prepare.py；旧 90/60 Hz mode 和普通关屏 DCS 序列保持，未合旧 DISPLAY_OFF 补丁。
- HWC：R14-hwc3-r2-atomic-doze.patch 对官方 Android17 QPR2 drm_hwcomposer 5b367c5aa8b86ec15318b4399b5be3cf6426653b 应用。与旧 HWC 同 AIDL Composer3 V5、原有 LZ4 early animation 和图形框架源码，新增标准 DRM atomic LP1 实际事务、状态回读、错误恢复。非匹配新内核不会暴露属性，不会误报 DOZE。
- 完整新 HWC ELF：android.hardware.composer.hwc3-service.drm，新 SHA256 4bbc4ba9a88e3cca10ecead9322f82e42bd0707b615c60780c997df2383813cf。经过实编全部 60 个生产 C++ 源、真实静态 native_handle 与 libdisplay_info 15 个 C 对象，链接实际原 vendor ABI，不是模拟库。原服务与新服务 17 项 DT_NEEDED 名称及顺序一致，ARM64 PIE、RELRO、NOW、NX；5 个新增强 UND 符号可由原 vendor libc++ 和 Android17 libc 实际参考库提供。

KMS 请求属性 FLAME_AOD_REQUEST_V1：0 NORMAL / 1 LP1_BLACK / 2 LP1_LOW / 3 LP1_HIGH。只读 FLAME_AOD_APPLIED_V1 与 FLAME_AOD_ERRNO_V1 反映硬件 DCS 命令完成，不把 DRM atomic swap 成功等同 LP1 I/O 成功。仅 exact Pixel4/NT37280/msm DSI 的真实 1080x2280 60 Hz 运行阶段可进入 LP1。原厂 60 Hz LP1/NOLP 的 0x39/0x38、80/122 ms 与 LP brightness 档位均按 Google 原厂源码。禁止 LP1 下模式切换到90；先退出 LP1 再恢复原刷新和输出类型。传输失败完整 OFF/reset 后回到原正常模式，不在同一不确定状态重试。

## 仅制作新 vendor 工程镜像，绝不修改原件

在 Linux/WSL 安装 e2fsprogs（debugfs、e2fsck），解压本包，将现有已授权、原 HWC 未改变、无 AVB footer 的 raw EXT4 vendor.img 作为输入：

    python3 patch-vendor-hwc-aod.py --input vendor_618_v29r5.img --output vendor_618_R14_AOD.img --binary android.hardware.composer.hwc3-service.drm

脚本严格要求原 HWC SHA fa84075c507c1561169395862a8857d2324236012e5330fab4397384ee7720cb，只替换 /vendor/bin/hw/android.hardware.composer.hwc3-service.drm，保留 uid0/gid2000/mode0755 和 u:object_r:hal_graphics_composer_default_exec:s0（含结尾 NUL）的唯一原 xattr。输出新副本、e2fsck 验证、核对新旧 SHA 并证明输入镜像字节未变；无 AVB footer 的工程镜像流程已通过独立真实 EXT4 fixture 测试。若输入签名/AVB footer 存在、原 HWC 不确切匹配或任何校验失败则停止，不签名、不重签、不移除 footer、不关闭 SELinux、不自动执行刷机。使用用户现有授权测试流程，不触碰其他 vendor 内容或物理分区。

## 实机验收

在已有 platform-tools PowerShell 目录，先正常启动配套 R14 镜像/测试 vendor（沿用现有工程启动流程），然后：

    $env:ANDROID_SERIAL='FLAME618'
    .\adb.exe devices -l
    .\adb.exe root
    .\adb.exe wait-for-device
    .\adb.exe shell getenforce
    .\adb.exe shell sha256sum /vendor/bin/hw/android.hardware.composer.hwc3-service.drm
    .\adb.exe shell settings get secure doze_always_on
    .\adb.exe shell dumpsys SurfaceFlinger | Select-String 'DOZE|refresh|Power mode' | Tee-Object .\Flame-AOD-before.txt

手动确认 AOD 关闭时息屏全黑，开启 AOD 后锁屏显示真正的时间/图标（背景黑、不是普通画面变暗）；测试亮度变化、唤醒、恢复正常显示和90Hz。重复锁屏/解锁三次。保留以下采集文本：

    .\adb.exe shell getenforce
    .\adb.exe shell dmesg 2>&1 | Select-String 'FLAME-AOD|nt37280|DSI|dpu|drm' | Tee-Object .\Flame-AOD-kmsg.txt
    .\adb.exe shell dumpsys SurfaceFlinger 2>&1 | Tee-Object .\Flame-AOD-SF.txt
    .\adb.exe logcat -d 2>&1 | Select-String 'doze|drmhwc|SurfaceFlinger|composer|avc: denied' | Tee-Object .\Flame-AOD-logcat.txt

不要直接写 DRM 属性、改 bl_power、直接发 DCS 或 setenforce。正常 LP1 入口日志 FLAME-AOD requested=2 applied=2 errno=0；档位请求可变 1/2/3，唤醒退出 requested=0 applied=0 errno=0。若出现 errno 非零、applied=5、屏幕异常、卡死，停止 LP1 重试，使用原正常版本/原包恢复并反馈。内核实际物理显示和系统休眠行为尚待实机验收。
