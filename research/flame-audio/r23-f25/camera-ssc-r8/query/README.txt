Flame-R8 相机/编码器公开元数据查询（R7 运行中使用）
不刷写、不重启、不安装 APK、不打开相机、不创建编码器、不改任何设置；
仅以当前普通 adb shell 查询 Camera2、CamcorderProfile 与 MediaCodecList(REGULAR_CODECS)。
不会执行 adb root 或 adb unroot。输出开始与结束的 boot_id、uptime、system_server PID，用于判断是否发生重启。

1. 保持 R7 解锁桌面，只连接这一部已授权 ADB 的 Pixel 4。
2. 将 ZIP 解压到 platform-tools\Flame-R8-Query（不要覆盖 R7 的原文件）。
3. 在 platform-tools 的 PowerShell 中执行：
   .\Flame-R8-Query\Query-R8.cmd
   需要已装的 Python 3.8+；无需 pip、无需装 APK。正常约数秒，最多约48秒。
4. 发回生成的 Flame-R8-Query-*.txt。即使某个 Android API 不可访问，日志中的实际错误也有价值；不要自行重新执行或改权限。
   工具只临时上传一个12KB只读DEX JAR到 /data/local/tmp，结束时尝试删除本次唯一文件。
   若当前 adbd 是root，工具安全拒绝，不自动改变用户身份。

查询结果仅用于定位 GCam 实际选中的第一个 AVC/HEVC 硬编、profileLevels、支持的尺寸/帧率和Camera2实际列表，不代表拍摄/编码已经可用。
离线通过Java API夹具及普通ADB/拒绝root/重启标记模拟测试；尚未在真实Android 17手机执行此query。
