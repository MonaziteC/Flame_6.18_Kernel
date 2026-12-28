# 可复现 HWC 构建 / 证据

原 HWC 保留现有 vendor ABI：实际用户旧 vendor composer3-V5 库 frozen hash 07c2ff93a65553c0f274ab0f688fd55f42402fac；新服务完整链接 ABI 与其一致。原有 ELF / 用户 vendor / 原有 .so 均未随附，必须由用户授权已有文件或正常 Android17 build tree 获得。

## 首选正常 AOSP Android17 R2 Soong

真实已有 Android17 R2/PixelOS 产品树时，不重建或降低其他图形功能：

    git -C external/drm_hwcomposer checkout 5b367c5aa8b86ec15318b4399b5be3cf6426653b
    git -C external/drm_hwcomposer apply --check /path/to/R14-hwc3-r2-atomic-doze.patch
    git -C external/drm_hwcomposer apply /path/to/R14-hwc3-r2-atomic-doze.patch
    source build/envsetup.sh
    # lunch 使用原已配置的目标产品，不发明产品/签名
    m android.hardware.composer.hwc3-service.drm

## 本次独立实际构建的来源和工具

- HWC source: https://android.googlesource.com/platform/external/drm_hwcomposer/+archive/5b367c5aa8b86ec15318b4399b5be3cf6426653b.tar.gz
- 上游该版本 .ci/Dockerfile 的 AOSPless ARM64构建依赖，只作为真实头与ABI参考：https://gitlab.freedesktop.org/-/project/5/uploads/cafa930dad28acf7ee44d50101d5e8f0/aospless_drm_hwcomposer_arm64.tar.xz
  SHA256 f792b1140861112f80c8a3a22e1af8e3eccf4910fe4449705e62d2032b713bf9；其中旧 V3 AIDL 不能用于本项目，已完全排除旧生成接口头。
- Android SDK37 官方 build-tools AIDL compiler、Android NDK r28c、Clang 22（clang-r584948 platform libc++ headers + 原 platform config），真实 Android17 binder NDK/C++/platform headers，生成的 ACK6.18 headers_install DRM UAPI。
- SDK37 AIDL 冻结 interface dirs 从 https://android.googlesource.com/platform/hardware/interfaces/+/refs/tags/android-17.0.0_r1/ 获取（冻结 API）：
  - common-V2: common/aidl/aidl_api/android.hardware.common/2；hash c32ddfdeb69c6e4a8a45519e6f9a39c4b66fd99f
  - graphics-common-V7: graphics/common/aidl/aidl_api/android.hardware.graphics.common/7；hash 83e58c8276ecf8c32a567b3830cd4d1c0b43bfdb
  - drm-common-V1: drm/common/aidl/aidl_api/android.hardware.drm.common/1；hash 1b5e9159609b3aa05e2c7158f3a1488fda2250d1
  - composer3-V5: graphics/composer/aidl/aidl_api/android.hardware.graphics.composer3/5；hash 07c2ff93a65553c0f274ab0f688fd55f42402fac
  hash_gen.sh 来自 Android17 system/tools/aidl/build/hash_gen.sh。运行 generate-frozen-aidl.py 采用 SDK37 真实 aidl --preprocess, --lang=ndk --structured --stability=vintf、精确 version/hash 并输入真实依赖，生成 V2/V7/V1/V5 header。
- 下载 Android17 R2 官方各 repo archive 到 r2-deps 目录子项（每个解包目录内文件从指定路径根开始）：
    - frameworks/native libs/math/include -> math
    - libs/ui/include -> ui; libs/ui/include_private -> ui-private; libs/ui/include_types -> ui-types; libs/ui/include_vndk -> ui-vndk
    - libs/arect/include -> arect; libs/nativebase/include -> nativebase; libs/nativewindow/include -> nativewindow
    - hardware/interfaces graphics/composer/aidl/include -> composer-utils, common/support -> common-support
    - external/lz4/lib -> lz4
    - external/libdisplay-info 完整源码 -> libdisplay-info
  使用 https://android.googlesource.com/platform/<repo>/+archive/refs/tags/android-17.0.0_r2/<path>.tar.gz 。
- Platform headers 入参目录中保存 Android17 platform libc++ config/headers 为 libcxx-platform-config / libcxx-r584948，以及 frameworks/native/libs/binder/ndk 对应 include_cpp、include_platform、include_ndk 为 binder-cpp、binder-platform、binder-ndk。
- vendor-libs 输入为用户授权原 vendor 对应的旧 HWC 服务及原有全部动态依赖；系统 reference 输入为 Android17 官方系统公开 ABI 的真实 libbinder_ndk.so、liblog.so。libsync.so 链接 ABI 参考来自官方 CI AOSPless libsync.vendor.so，SONAME libsync.so，原服务与新服务都只需相同 sync_wait@LIBSYNC。不安装、不分发参考库，不改变原 vendor/system 的依赖。

rebuild-hwc-r2.py 完整按照实际 Android.bp 60 个生产源、NativeHandle.cpp 和 libdisplay_info 15 个 C 源（Android官方 genrule 空 PNP 表）构建，目标AArch64 Android API37（最终 NDK r28c 链接 CRT min/API35兼容，目标是真实 Android17 API37），严格不使用 V3 或模拟接口。所有 vendor deps 按原直接名单链接，强制无未解析本 ELF 符号，保留原17项 DT_NEEDED 顺序。运行 --help 查看完整本地授权输入参数。

本包离线建好新 ELF 的 SHA256 与静态证据：
- Kernel nested patch a52c87efc2b57a8659360b8548b43d1158ebd1e5ec8f4049a82f8c87c2231306
- QPR2 HWC patch 81b13692bd1375ee7a5dad5dbc8857dda681358f6aebaf52cecf2886bd90b466
- Replacement ELF 4bbc4ba9a88e3cca10ecead9322f82e42bd0707b615c60780c997df2383813cf
- Actual kernel: panel, panel bridge, DRM bridge connector, MSM atomic tail, each opt-in on/off, eight actual ARM64 object builds -Werror PASS.
- Actual HWC: 60/60 Android.bp production sources + real native handle + real 15-source static display-info compiled and linked. Exact 17 dependencies and order match the old service. No new dynamic libraries. Existing libdisplay_info static/Math headers rebuilt from actual R2; only warnings in external official sources treated with narrowly scoped flags, no mock production interfaces.
- Original and new strong dynamic UND sets each 236; new 5 symbols two C++ std::string methods and three standard libc functions, verified original vendor libc++ and AOSP17 libc references export them. ELF ARM64 PIE; RELRO, BIND_NOW, NX. Runtime physical panel still unverified.
- Tests: LP1/NOLP stock wire sequence 85 cases; atomic property state checks 119 cases; actual HWC property helper 40 cases; raw EXT4 updater preserved exact original metadata on real independent fixture and checked source unchanged.

Test commands after applying patches:
    cc -std=c11 -Wall -Wextra -Werror -O2 -I<ACK>/drivers/gpu/drm/panel ../tests/test_lp1.c -o test_lp1 && ./test_lp1
    cc -std=c11 -Wall -Wextra -Werror -O2 -I<ACK>/include ../tests/test_kms_lp.c -o test_kms_lp && ./test_kms_lp
    c++ -std=c++17 -Wall -Wextra -Werror -O2 -I<HWC> -I<libdrm-include> -I<libdrm-uapi> ../tests/test_hwc_flame_aod.cpp <HWC>/drm/FlameAod.cpp -o test_hwc_flame_aod && ./test_hwc_flame_aod
