# Flame rear-wide camera vendor 最小权限与部署契约（独立只读审计）

目标：实际 PixelOS17/F15 vendor policy + F18 mainline CAMSS 后广角，已有 HAL3/libcamera、真实 HIDL2.4 provider、Mapper5、签名软件 IPA。此报告只验证现有权能，**不修改任何 CIL、镜像、设备、system、音频/SSC**。旧 F15 10/10 CIL SHA 与此前实机核对完全相同，vendor_sepolicy.cil SHA 5caaf89425af5d550d19e1f1b7f40f70923b5f15f60afdac20c6ad8d018f7cdc；旧 baseline strict neverallow 历史问题仍未全解。下述方法没有新增政策权限，也不允许启动政策检查跳过项。实际安装后的 label/服务/物理出帧不能由静态审计代替。

## 1. 关键实发现并解决路径选择

构建的 libcamera sysfs enumerator 原本读取 /sys/bus/media/devices、/sys/dev/char/<major>:<minor>/uevent；真实 F15 hal_camera_default 对 generic sysfs dir read/open=NO，file read/open/getattr=NO。已有 sysfs_camera 只覆盖旧 ac4a000/ac4b000.qcom,cci，并非主线 CAMSS；不应加 generic sysfs read。已通知 HAL 实现 Android 条件下受限 /dev 枚举：扫描 mediaN 节点，MEDIA_IOC_G_TOPOLOGY 找到 entity 的真实 dev_t 后，通过有限 videoN/v4l-subdevN 字符节点 lstat+st_rdev 确认对应路径，拒绝符号链接/异常类型/冲突。自身 /dev device dir read/open/search/getattr 已准；不需要新 SELinux 规则。sensor Identity 同理用真实后广角 topology/IMX363 i2c地址、主线固定物理 route、V4L2 orientation/rotation，而非虚构 OF 节点或任意设备ID；在该 Flame 条件路径中禁止 raw factory fallback 到原 sysfs firmwareNodePath。需最终审核完整构建实际启用条件，不能只改编译时未选分支。

## 2. 原厂设备节点、SELinux 与实际 ioctl

授权本地 F6/F15 原 vendor /etc/ueventd.rc 已有：
- /dev/video*, /dev/media*, /dev/v4l-subdev* = 0660 system camera
- /dev/dma_heap/system = 0444 system system
- /dev/dri/renderD* =0666 system graphics；/dev/dri/card*=0660 system graphics（现有正常 GPU/Mapper 约定，不加权限）。

实际 vendor_file_contexts：
- /dev/video([0-9])+、/dev/media([0-9])+、/dev/v4l-subdev.* 均 video_device:s0；
- 平台默认 /dev/dma_heap/system → dmabuf_system_heap_device:s0（此前实际设备节点观察已确认该标签）。
- 不用旧 /dev/camera 私有 ABI、任意 I2C、/dev/mem、/dev/ion，不扩展调用范围。

实际已存在 F15-policy binary AV 检查：hal_camera_default→video_device chr_file open/read/write/ioctl/map/getattr/lock 全YES（lockf/F_TLOCK 所需 lock）；dmabuf_system_heap_device open/read/ioctl/map/getattr YES、write NO。DMA heap 节点 O_RDONLY|O_CLOEXEC 正确，DMA_HEAP_IOCTL_ALLOC 返回 O_RDWR|O_CLOEXEC dma-buf FD，绝不能放宽节点 mode 或改变 owner。实施 Android simple ISP 应选 SystemHeap，仅在该受控真实 heap 不可达时明确失败，不依靠 UDmaBuf/CMA 未验证 fallback。

本目录 xperm-query.c 在 host 仅读现存匹配政策 binary，遍历 AVTAB 和 concrete/attribute membership，不编译或加载系统政策。结果 hal_camera_default→video_device、dmabuf_system_heap_device、camera_device、hwbinder_device、vndbinder_device chr_file xperm entries=0 conditional_rules=none；binder_device 已有 Android 正常 unpriv binder xperms driver0x62。ACK security/selinux/avc.c avc_has_extended_perms 规定无扩展规则时只检查 base AV，故现有 video_device ioctl base 已允许标准 media/V4L2 请求，包括：
- MEDIA_IOC_DEVICE_INFO 0x7c00、ENUM_ENTITIES 0x7c01、SETUP_LINK 0x7c03、G_TOPOLOGY 0x7c04；
- VIDIOC QUERYCAP 0x5600、ENUM_FMT 0x5602、G/S_FMT 0x5604/05、REQBUFS 08、QUERYBUF 09、QBUF 0f、EXPBUF 10、DQBUF 11、STREAMON/OFF 12/13、QUERYMENU 25、SUBDEV_G/S_ROUTING 26/27、SUBDEV_G/S_SELECTION 3d/3e、TRY_FMT 40、G/S_EXT_CTRLS 47/48、ENUM_FRAMESIZES 4a、DQEVENT 59、SUBSCRIBE/UNSUBSCRIBE_EVENT 5a/5b、PREPARE_BUF 5d、G/S_SELECTION 5e/5f、SUBDEV_S_CLIENT_CAP 66、QUERY_EXT_CTRL 67（均 driver 0x56）。
- DMA_HEAP_IOCTL_ALLOC 0x4800。DMA_BUF_IOCTL_SYNC 0x6200 对 dma_buf_getfile 的 alloc_anon_inode S_PRIVATE 对象，ACK selinux ioctl 先 FD__USE 然后对 S_PRIVATE inode 返回0；实际 camera↔cameraserver、camera←graphics allocator FD use 允；不需要新增设备类/所有域 xperm。无证据支持泛 ioctl 授权或额外 raw device 权限。

Own memfd：F15 已启用 policycap memfd_class，hal_camera_default self memfd_file create/read/write/map/getattr YES。ACK ftruncate 的 do_truncate 带 ATTR_FILE，selinux_inode_setattr 检查 FILE__WRITE（不是必须 SETATTR）；F_ADD_SEALS/fcntl 无额外 ioctl 权限。自身软件 ISP stats/params 安全共享可沿现有规则，无需旧 ashmem 或改 sys.use_memfd、音频政策；HIDL FMQ 使用既有 Android CIL 双域 memfd/FD 传输。

## 3. HIDL、VINTF、init

原 vendor 根 manifest target-level=7；授权本地原 /vendor/etc/vintf/manifest/android.hardware.camera.provider@2.7-service-google.xml 形式 AIDL ICameraProvider/internal/0 版本1（SHA 76be4668c3a75d2ea1774c5785f8bfae76eb11e7e7a31f2c26f1bad8e8df806b），原 RC（SHA 17e09328c75ac2221cf94ba170f506c795066fc95323a5c44fec4cf52f80f692）是 vendor.camera-provider-2-7-google，class hal/user system/group system/SYS_NICE/oneshot。F15 改动脚本未触及上述路径，但实际用户镜像可能后续另改 RC，因此部署前 hash-lock 该两文件，拒绝意外版本。

新的真实 HIDL2.4 provider main registerAsService("legacy/0")。采用官方 HIDL路径 /vendor/bin/hw/android.hardware.camera.provider@2.4-service_64（现有 file_contexts 精确命中 hal_camera_default_exec；init→hal_camera_default 域转换已存在）。vendor-only 原子替换旧单一 camera fragment/启动定义，不能留 AIDL internal/0 和 HIDL legacy/0 两个相互冲突的摄像头服务。新 VINTF fragment 声明 HIDL format,hwbinder transport,android.hardware.camera.provider @2.4 ICameraProvider legacy/0，与 framework level7 参考 matrix 的 HIDL2.4–2.7 instance regex 匹配；实际 PixelOS matrix、其他 ODM fragments 与运行时服务注册需要检查，不能只凭参考 matrix 宣称成功。init class hal,interface android.hardware.camera.provider@2.4::ICameraProvider legacy/0,user cameraserver,group 至少包含 camera（满足 0660）；按真实所需加入 SYS_NICE/任务 profile，不能给 root、不加原厂无关组权限。原 /dev/vndbinder/HWBinder 路径和服务名保持标准；hal_camera_default→hal_camera_hwservice add/find、hwservicemanager binder call/transfer、hwbinder read/write/open/ioctl/map、vndbinder/binder、camera↔cameraserver FD use 真实许可均已有。无需自造 hwservice_contexts 或 SELinux 域。

旧 /vendor/lib64/hw/camera.msmnile.so 正常标签 vendor_file；实际 property ro.board.platform=msmnile，HAL loader 使用 module id camera；新 HAL3 HMI 放既有 module 路径，mode 0644 root所有者，私有 DSO默认 vendor_file 即可，不重新标记所有库为 same_process_hal_file。实际 vendor libui.so 支持 Gralloc5Mapper；原 /vendor/lib64/hw/mapper.minigbm.so 保持 same_process_hal_file，现有 vendor_service_contexts mapper/minigbm=hal_graphics_mapper_service。hal_camera_default 对正式 mapper 和 allocator service find 已准；private stable C Mapper5 仅 dlopen 此现有文件，同域 register/lookup/execute,map 均获准。官方 HIDL provider HandleImporter 使用 GraphicBufferMapper，应实际验证 Gralloc5Mapper 已加载、缓冲区导入成功且失败即拒绝。Vendor C++ ProcessState 初始化 /dev/vndbinder 是官方 HIDL做法；AIDL allocator 通过 libbinder_ndk system公共 namespace，需匹配的 Android linker 配置/ABI，不要盲目改 binder driver 或放宽服务发现。Provider 最终依赖闭包、实际 system liblog/sync/AIDL/HIDL ABI，须独立核实。

## 4. IPA 签名、配置和执行

现有 libcamera config HAVE_IPA_PUBKEY=1；实际 signed ipa_soft_simple.so + 匹配 .sign 应同置 /vendor/lib64/libcamera/ipa（非任意可写路径）；模块名 simple。配置 fallback uncalibrated.yaml 位于 /vendor/etc/libcamera/ipa/simple/uncalibrated.yaml 或编译默认 /vendor/share/libcamera/ipa/simple/uncalibrated.yaml。私有共享对象 vendor_file、/vendor/etc 配置 vendor_configs_file；hal_camera_default 对这些 dir search/read/open、file read/open/getattr/map/execute 已准。不能从其他机型挪校准，未调校色彩不可宣称厂级质量。
签名 valid→正常 in-process IPA；签名无效或 forced isolation→原代码可能尝试 /vendor/libexec/libcamera/soft_ipa_proxy。真实政策 generic vendor_file execute_no_trans=NO，应保持失败关闭，**不授权执行任意 vendor worker，不降签名校验，不改 system policy**。Worker 没有运行需求时无需随测试包启用。若未来确实需要可信隔离 worker，则另行专用 label/domain/最小 IPC/strict build，不能借用其它服务。只交付公开验证 key/签名与必要模块，不交付私钥。无读取或写入用户校准/照片。

## 5. 最终条件与建议

源码条件下有可行的完整最小权限路径：用现有 camera HAL domain +实际 VINTF 声明 + 标准 media device ACL + 正常 system heap + 真实 Mapper5 + 签名 IPA，避免新 SELinux 规则。此前通用 sysfs 读取的具体不兼容已交 HAL 实现修复；需实际构建启用、检查其余路径无隐藏 sysfs 读或 provider buffer 错误。启动后必须验证真实 process label/device label、单一 provider 服务和真实相机 ID、前后摄像头仅支持已验证目标，不虚构其他设备。只有实际 CAMERA API preview/录像或图片获取到预期普通后广角真实帧，才能称功能正常。无需改变已有音频、SSC、HAL、persist 或系统权限。

## 6. 最终已安装 stage 静态复验

新一轮后广角设备节点与所有权修复后，最终 camera overlay 9/9 SHA256 manifest 全部匹配，实际文件数9，无 worker、开发头文件、旧 STL 或其他未列文件。与 definitively hardened provider 及3个 HIDL DSO 联合11个 ELF 全部 AArch64、无 DT_RPATH/DT_RUNPATH。独立 OpenSSL 对最终安装 IPA 返回 Verified OK；最终 libcamera 的嵌入公钥 DER SHA256 2d8fa66c3c4bd95be0d2b34e729b11e8ae16f41de2fe67bd368e23e0e1be0ff6 相符，针对最终 tampered fixture 返回1并明确 bad signature。最终 HMI GLOBAL OBJECT size344，provider PIE。实际11个 ELF 对原 vendor libc++_shared.so 的 NDK C++ 动态 symbol union155，缺0；原 runtime SHA f9992c4ba6b7c5a716e3a202fceb1ce029d6a2b0605838ac6b3219f489dd7970 保留，不替换，不应因整套 export 集合不同而覆盖。验收脚本和最终 SHA/结果 final-stage-verify.txt 随研报告仅记录 host 检验，不含设备记录、私有二进制、签名私钥或系统/SELinux 改造。

用于以上 AVTAB 验证的 host 参考 policy.actual.F5 SHA 1a44b044c22d768849a159be3d3ef81e5d6b87ca5cbc164e3d9e1ace5d7fd57c，其 vendor_sepolicy.cil SHA 与实机5caaf...完全相同；非直接读取真机已加载 binary（UID2000 拒绝），且不复制/发布该 binary。额外已有 init→hal_camera_default process transition、init→hal_camera_default_exec execute/open/read/map，目标域 entrypoint、self SYS_NICE 均 YES；setuid=NO，保持不变。
