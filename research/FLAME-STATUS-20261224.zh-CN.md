# Pixel 4 / Flame 6.18：研发交接（2026-12-24）

## 当前目标和约束
目标是用户自有 Pixel 4 的 **临时诊断启动**，采集真实失败日志，恢复原有安全服务的正常功能，最终进入现有 PixelOS 17 桌面。临时诊断不等于重编整套 ROM。不得把裸 Image、辅助脚本、独立虚拟测试或旧工程包称为可用启动成品。保留既有启动验证、认证、加密及权限；未经实际验证不要改变里程碑。研发已按用户指示停止。

## GitHub 已同步的基线（实际检查）
- 开发分支：[`develop@ddbeeb587e4d61a4dc6a3de5c4b6e90151952851`](https://github.com/MonaziteC/Flame_6.18_Kernel/commit/ddbeeb587e4d61a4dc6a3de5c4b6e90151952851)。本次新增仅 ACK 工作流的正常手动构建入口，未变更内核源/配置。
- ACK 源码：`3dd93d5f1d922d5aa97103f2322c46b724c62e17`。
- [ACK CI 51538349482](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/51538349482) 全部 11 步成功。真实 Image、Image.lz4、DTB 已生成；[原始构建归档](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/51538349482/artifacts/17748746657) 82,175,495 B，CI 报告 SHA-256 `f6ecdab5af02b3166742e0c8fcd4eebc117d76ca2bfcdcf1b9fcd375d56e35c4`。**不是完整临时启动包，不要让用户直接测试这个归档。**
- 普通图形源码已在 develop：`research/graphics/0001-simpledrm-accept-android-linear-abgr8888.patch`；`research/graphics/android17-split/0001-composer-select-kms-driver.patch`；`research/graphics/android17-split/0002-minigbm-msm-strict-linear.patch`。此前 [GBM 双 ABI CI 51512710714](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/51512710714) 成功（`cea2badc`），不是新内核或产品启动测试。

## 最后一次真机状态
最后一份用户真机记录仍是 V29。历史十次可比较启动观察均出现存储服务进程开始后停止、直到记录结束未恢复，且即使未启动图形合成服务亦有同类现象；未见 Zygote/System Server 启动。现有定期状态采样没有真实错误正文，不能确定停止原因或加密存储状态，也不能将进程出现等同功能正常。历史 V29 CI [51119091431](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/51119091431) 为旧工程诊断产物，不能当作当前产物。新内核没有经过真机启动。

| 启动组件 | 状态 |
|---|---|
| Bootloader → Linux，设备树/内核初始化 | 🟢 历史真机验证 |
| 存储与 Android init | 🟡 部分启动记录；存储完整就绪未证实 |
| 原生服务管理器、基础 DRM | 🟢 历史真机观察 |
| Adreno GPU、Mesa、minigbm | 🟡 工程编译/独立测试 |
| Allocator/Mapper、DRM Hardware Composer | 🟡 独立构建与虚拟环境功能验证 |
| 安全服务与加密存储 | 🔴 未验证正常 |
| SurfaceFlinger、Zygote/System Server、Launcher | 🔴 未到达完整正常启动 |

## 既有研究结果（不要当作真机验收）
- Composer3 V5 ARM64/API37 及配套库独立编译；92 项测试、官方参考 APEX 结构与依赖审计通过。未验证本机实际注册、主屏回调。
- Mesa 的 API37 非 stub Freedreno 双 ABI 10 个独立库编译及严格链接；共 16 KiB 对齐，独立复建哈希一致。虚拟 virgl 是另一独立验证后端，不证明物理 Adreno。
- Allocator V3/Mapper5 双 ABI 编译、链接、接口/序列化及独立组件测试通过；实际 ARM64 虚拟 GPU 经过分配、映射、合成和真实 KMS 提交。完整虚拟 GPU CLIENT 路径 8 帧，两个源与两个目标总计 4,096,000 像素一致，GPU 与 KMS fence 验证通过。非 Flame MSM 真机结果。
- 实际历史 Image（项目提交 `f5ea28f`，CI [51299679545](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/51299679545)）两轮纯合成 EXT4/F2FS 文件系统挂载、写入、同步、重挂及逐字节验证通过。配置含 UFS/SCSI/EXT4/F2FS；未验证物理 UFS 或实际安全服务。不能外推当前提交已实测。

## 未同步的候选源码 / 资料（重要）
工作区在执行环境重置后缺少此前 `flame_ci_internal_20261224/` 研究目录。没有确认远程副本；以下只是先前验证过的候选及原文件名，**内容不在本次提交内**，不应凭记忆重建并声称为原验证代码。
- minigbm 普通稳定 DMA heap C API 兼容候选：`0001-gralloc-dmabufheap-stable-c-api.patch`。
- 普通 Mapper/AIDL client-reserved-region 修复候选：`0002-allocator-mapper-reserved-region.patch`（当时 SHA-256 `bd2bf29ff547934e4d3dd08be47db05d1d8f318389f14ef5462d450cdcba6539`），在虚拟设备真实普通 4KiB 保留区读写通过。
- SimpleDRM 普通线性 BGRA8888 兼容候选：`0002-simpledrm-accept-android-linear-bgra8888.patch`，普通主机像素验证通过，未并入当前 Image。
- Mesa 普通模块元数据、图形构建/打包验证与虚拟 GPU 测试源码曾在本地，未确认远程备份。
- 不公开用户原始日志、私有资料、ROM 二进制或无关文件。本交接文件只整理已有可核实的非敏感状态，不启动新研发。

## 接手优先级
1. 目标是可用的临时诊断启动与真实故障日志，不要求完整 ROM。先区分原始内核产物与匹配可用的临时诊断包；只使用正常受支持、保留原有保护的设备测试方式。
2. 获取真正对应这次启动的普通存储错误及服务退出/就绪证据，而非继续重复旧定期采样。现有资料未证明 vold 停止根因或安全服务正常。
3. 保留安全/存储链与图形链独立验收：实际正常服务与存储就绪、物理 GPU、主屏初始化、SurfaceFlinger、Framework 和桌面逐项验证。
4. 未保存的候选代码先从确切备份恢复并校验，然后才可评价或合并；没有备份就重新验证，不假装原候选已提交。

**当前没有可交付的新版临时启动包。** 用户已要求停止，不再自动编译或修改其他分支。
