# Pixel 4 内核探测构建

固定 Android 17 ACK 3dd93d5f1d922d5aa97103f2322c46b724c62e17。Ubuntu 24.04 安装工作流中的依赖后在干净工作区运行 `bash scripts/build.sh`。使用 Kbuild、LLVM 和定制配置，未进行 GKI 认证。源码版本写入 ACK_SHA。工具链随发行版更新。

设备树来自 [postmarketOS v7.0.0-sm8150](https://gitlab.nura.eco/soc/qualcomm-sm8150/linux/-/raw/v7.0.0-sm8150/arch/arm64/boot/dts/qcom/sm8150-google-flame.dts)，原件 SHA256 为 12d8c7aa02815ec42a0a9e87868d964d6fb507c00c96060332dfc079d046b6ad。保留 BSD-3-Clause 标识和作者信息。6.18 缺少 pm8150b_fg、pm8150b_charger、uart13，移除对应引用和蓝牙子节点。USB2 固定外设模式。暂时关闭显示、GPU、Wi-Fi、ADSP、CDSP 和 MPSS。尚未验证供电、温控、保留内存和启动。

先用独立 dtc，再用 Kbuild 编译。两次均检查机型、UFS 和 USB。dtc.log 保留警告。gki.config 与 flame.config 可用于比对；missing-builtins.txt 非空将导致任务失败。即使成功，Image.lz4 和 DTB 也不能直接刷入原系统。未打包 ramdisk、DTBO 或 boot.img。

## 增量编译

完整 ACK 构建使用 ccache 缓存 Clang 编译结果，最多 4 GiB。每次依然重新生成配置、设备树并链接内核。缓存按编译器版本和二进制指纹区分。每次成功构建保存新快照，下次优先恢复同一工具链最近的快照。缓存未命中或被清理时会重新编译。查看 Actions 任务摘要或 artifacts/ccache.txt 获取实际命中统计。需要强制冷构建时递增工作流中缓存前缀的版本号。

本地先安装 ccache 和 Clang，再运行 `USE_CCACHE=1 bash scripts/build.sh`。默认本地构建和配置预检不要求 ccache。仅改 probe 下的诊断程序或 Windows 脚本时，复用 probe.yml 固定的已成功内核和引导器产物；过期后需要更新对应运行编号。U-Boot 保持独立编译。
