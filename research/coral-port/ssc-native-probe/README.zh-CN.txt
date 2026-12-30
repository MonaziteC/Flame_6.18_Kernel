Pixel 4 Flame 6.18：独立 SSC / 普通加速度计验证

此工具不安装 HAL、不替换 CHRE/SSC listener、不访问 FastRPC、不写 registry/persist、
不操作摄像头、人脸、Soli、激光、其他传感器或系统属性。不改变 SELinux，也不重启。
只有明确选择 Accel 才发送普通 10Hz 加速度计临时采样请求，最多 5 秒。
故障时尊重真实 errno、QMI result、DSP 错误；如果没有服务或 SUID，立即停止，不乱猜地址。

将 ZIP 解压到现有 Windows platform-tools 目录，打开 PowerShell。
手机保持当前已开机桌面。若有多个 ADB 设备，先 .\adb.exe devices -l，
命令显式 -Serial 选择真机。下面例用 FLAME618。

第一步只读正常发现：
powershell -ExecutionPolicy Bypass -File .\Test-FlameSSC.ps1 -Mode Discover -Serial FLAME618

它只查唯一 SSC service=400, version=1, instance=0；随后请求一次普通 accel SUID，
register_updates=false / default_only=true。必须真实收到 QMI ACK、client_id 和唯一非零
ACCEL_SUID 才算发现成功。如果失败，只把生成的 Flame-SSC-Discover-*.txt 发回，不执行第二步。

第二步仅在你明确希望进行短时采样时：
powershell -ExecutionPolicy Bypass -File .\Test-FlameSSC.ps1 -Mode Accel -Serial FLAME618

工具会重新验证现场 SUID，不使用上一次的陈旧值。出现 tilt phone now 后请缓慢改变手机朝向，
不必摇晃。它只打印真实 3 轴加速度、DSP 时间戳和样本状态，不造值、不认示例为实测。
结束发送实际 disable 请求（等待最多 0.9 秒回应），关闭 QRTR 客户端并删除临时可执行文件。
如 disable_ack=not_observed，则不要盲目再次采样；将 TXT 发回。
两个命令输出各自的完整 TXT，请发对应日志，不需要刷任何包。

权限：要求实时 Enforcing，且设备为 Flame / 6.18.x；打印 uname 与 uid。
没有自动 adb root。如果当前域不能打开 QRTR 或读取 Enforcing，直接 STOP；
不要关闭 SELinux、更改设备权限或额外 sid/service。既有合法 adb root 已授权的用户
可自行按正常工程调试流程进入 root ADB，但程序和脚本都不尝试取得新权限。

证据边界：
SSC_SERVICE 不是传感器已工作；QMI ACK 不是 SUID；ACCEL_SUID 不是数据。
至少 3 个按序真实采样且数值有限才证明原始 SSC 数据路径；
非零 max_axis_delta_m_s2 和实物方向变化相关时，才说明物理输入有反应。
样本 accuracy/status 仍只是 DSP 报告，不能推断 Android sensor HAL、Oslo、CHRE 或所有 sensor 已正常。
当前旧 listeners 可能导致 registry 未建、服务不发布或查不到 SUID，这些都是有效阻塞结果，
不是可以强制绕过的权限问题。

协议基线：Qualcomm Sensing Hub 官方源 32d44975332769f62cd6ce068a4a3add66f324e3
https://github.com/qualcomm/sensinghub/tree/32d44975332769f62cd6ce068a4a3add66f324e3/apis/proto
sns_client.proto / sns_std.proto / sns_std_type.proto / sns_suid.proto / sns_std_sensor.proto
https://github.com/qualcomm/sensinghub/tree/32d44975332769f62cd6ce068a4a3add66f324e3/core/qshQmiIDL
该公开 IDL 确定 SSC QMI service/msg/TLV 16-bit array length 等；native QRTR 查询结构来自 Linux UAPI。
源代码单独随包附带，无任何原厂文件或二进制 blob。

云端 ARM64 NDK r28c API34 通过，HOST 独立 wire fixture 验证了正确 SUID 编码、合法 QMI ACK 和
样本 protobuf，拒绝截断、错误 TLV 内长、非有限 float、重复时间戳。
HOST 测试仅为合成样例，不是实机结果。
