Pixel 4 Flame / F18 + Coral 后摄实际 RAW10 数据链验证工具
无需重新启动手机，无需重编内核，不刷分区、不换 vendor。
本包不包含 Android Camera2 HAL：现有 Google/Qualcomm CamX provider 依赖 4.14
私有 CAM_REQ_MGR，当前 6.18 CAMSS 使用标准媒体图。这是需要独立移植的部分。
本次目标是实际读取 4032x3024 RAW10 帧，区别硬件仅绑定和真实可采集。

确认已进入现行 F18 + Coral 内核桌面，关闭系统相机/其他相机应用。
把解压文件置于 platform-tools 目录（adb.exe 同级）。ADB 已授权且已是 root；
若尚未获得 root，在已允许的情况下可手动执行 .\adb.exe -s FLAME618 root。
工具不主动重启 adb，不关闭 SELinux，不改权限策略。

只执行一次：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Flame-RearRaw.ps1 -AdbPath .\adb.exe -Serial FLAME618

默认 capture，实际普通后置广角采集四帧，建议面向普通明亮物体。
仅交换临时诊断程序及文字元数据，绝不保存/返回照片、RAW 图或任何像素。
如需无光学拍摄的传感器内建电子彩条，可显式使用 -Mode pattern；仅读媒体图 -Mode inspect。
不会开启闪光灯、红外、Face ID、Soli、前摄或其他摄像头。若存在活动媒体链路，立即拒绝，不切换。
每次捕获用时有界，完成/失败均尝试停止流、恢复控制/格式并关闭本次打开的链接。
任何失败、超时或清理异常，不要当次重试；回传一个 Flame-RearRaw-*.txt。

成功标记：连续四帧每帧合法大小、帧序号前进，四个条带均有非零非均一有效 RAW10 像素，
cleanup=PASS errors=0，RESULT=OPTICAL_RAW10_PASS。
这是硬件数据路径证据，不等于 Android Camera2/系统相机已可用。
ARM64 原生工具已编译，28 项 host mock 测试覆盖成功、每个变化点失败、超时、坏帧、
错误机型、活动链路拒绝和 cleanup 异常。模拟数据并非真机拍摄结果。
