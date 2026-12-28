Flame R17 配套原生音频 vendor 小差异（基于已知R15充电+音频权限+AOD vendor）
仅对原验证源 vendor_618_v29r5_R15-health-audio-AOD.img (SHA256 466ca63560f4127ed2fc2a0f183dce435166e5ac2bfc5f25c3c18fd7b43b7585) 创建新副本。
Windows PowerShell，不需WSL：
powershell -ExecutionPolicy Bypass -File .\Apply-FlameR17NativeVendor.ps1 -Source .\vendor_618_v29r5_R15-health-audio-AOD.img
或 python .\Apply-FlameR17NativeVendor.py .\vendor_618_v29r5_R15-health-audio-AOD.img

输出 vendor_618_v29r5_R17-native-audio-AOD.img
SHA256 ce0eb118e47965b20998109c671826acc980233d9cf424fc91b12a8aea00da88，大小 941215744 字节。
不改原件、不自动刷机、无需任何用户校准数据；原 vendor HWC AOD及policy十条修复不变。
仅更新实际32bit primary HAL和新保护伴随库、native XML、真实deep_buffer仅48k采样率修正、同源8文件ACDB alias硬链接。
原厂原始board资产未复制给用户；此差异仅包含新变化字节。
实际全图SHA、范围、inode/权限/原标签、e2fsck 已核对；需配套正确R17内核后实机验证，不宣称已出声。
