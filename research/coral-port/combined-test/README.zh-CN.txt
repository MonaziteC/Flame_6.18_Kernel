相机 + 传感器联合验收 v2（只采集、不改系统）

1. 用联合包的正常启动命令进入桌面；等待开机完成。不要手动启动 DSP/重启任何 HAL。
2. 正常打开后置相机，观察预览、拍一张普通测试照、退出并重新打开相机。记录三步实际结果（不要上传照片）。移动/转动手机、改变光线、正常尝试近距感应；不使用任何 IR/雷达/闪光灯强制测试。
3. 将 Collect-Camera-SSC-Combined.ps1 放到有 adb.exe 的 platform-tools 目录，在该目录运行：
   powershell -ExecutionPolicy Bypass -File .\Collect-Camera-SSC-Combined.ps1
   若第一份 TXT 显示 dmesg 或 pstore 权限不足，可选：
   powershell -ExecutionPolicy Bypass -File .\Collect-Camera-SSC-Combined.ps1 -Root
   默认不提权；-Root 仅尝试已授权的 adb root，原本是普通 adbd 则采集后恢复普通状态并核验。原本 root 则保留。所有子命令有超时，拒权、失败、空结果均入 TXT。
4. 发回脚本最后打印的唯一 Flame-Camera-SSC-*.txt，以及手动试验结果（预览/拍照/重开、传感器表现）。TXT 包含 Android 相机和传感器状态/事件，不含照片内容。包含实际 /vendor 挂载、唯一新文件 SHA256、SLPI 的真实 canonical 路径和相关 genfs label，帮助判断是否启动了正确配套 vendor；先自行检查再发送。
