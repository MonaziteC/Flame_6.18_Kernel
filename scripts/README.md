# 通用内核构建

在 develop 的干净工作区运行 `bash scripts/build.sh`。依赖见 [Actions 配置](../.github/workflows/ack.yml)。此流程用 LLVM 和 Kbuild 做初步编译，不提供 Google GKI 认证或设备启动保证。

首次取 android17-6.18 分支当前提交。用新工作区运行 `ACK_REF=$(cat /path/to/ACK_SHA) bash scripts/build.sh` 可复用同一源码提交。工具链版本随 Ubuntu 更新，尚不保证逐字节复现。

补丁分别放入 patches/android、sm8150、flame、drivers 对应子目录，按目录顺序和文件名字典序应用。请用数字前缀排序。设备树补丁必须同时修改 Qualcomm Makefile，脚本才会尝试编译 flame DTB。

如构建失败，先查看 build.log 第一处错误。缺少 SHA256SUMS 表示产物未完整生成。不要将通用 Image 直接刷入手机。
