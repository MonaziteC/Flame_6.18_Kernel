Flame F25 R10: SSC stability + camera + native Venus joint diagnostic
仅 Android B 槽 vendor，RAM 引导，不刷 boot/system/persist；原 A 槽保留。
要求：Windows PowerShell 5.1 与原 platform-tools。旧 R9 vendor 精确 SHA 仍保留。
本次纠正 QRTR 非阻塞流控、ASH watchdog 竞态、真实 SLPI 世代和 listener/真实 RAM catalog 恢复。
自动亮度不修改。相机4库和原厂 codec 声明保持 R9；硬解尚无真机通过，Android C2 默认关闭。

1. 将 ZIP 解压成 platform-tools\Flame-R10，不要覆盖 Flame-R9。
进入原 platform-tools PowerShell，运行：
Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R10\Flash.ps1 -BuildOnly -OldVendor .\Flame-R9\vendor_Flame_R23-F25-Camera-SSC-R9-DIAGNOSTIC.img
目标：Flame-R10\vendor_Flame_R23-F25-Camera-SSC-R10-RECOVERY-DIAGNOSTIC.img
目标 SHA256: 7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4
若 R9 原始镜像在别处，替换 -OldVendor 的路径。只接受 R9 SHA f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9。

2. 以下各个阶段出错即 STOP，绝不盲目连续执行：
function Get-OneFlameFastboot {
    $d = @( .\fastboot.exe devices | Where-Object { $_ -match '\S' } )
    if ($LASTEXITCODE -ne 0 -or $d.Count -ne 1 -or $d[0] -notmatch '^([A-Za-z0-9_.:-]+)\s+fastboot\s*$') { throw 'STOP: expected one fastboot device' }
    $Matches[1]
}
.\adb.exe -s FLAME618 reboot bootloader
# 等 Android 原始 bootloader 显示后：
$fb = Get-OneFlameFastboot
.\fastboot.exe -s $fb getvar product
# 必须为 flame。
.\fastboot.exe -s $fb set_active a
.\fastboot.exe -s $fb reboot fastboot
# 等 fastbootd 可识别后：
$fb = Get-OneFlameFastboot
.\Flame-R10\01-Flash-R10.cmd -Serial $fb
# 只有所有设备/分区/SHA 门禁成功才要求输入 FLASH-F25-CAMSSC-R10-DIAGNOSTIC。
# 该脚本只写 vendor_b，然后返回原始 bootloader。
$fb = Get-OneFlameFastboot
.\fastboot.exe -s $fb set_active b
.\Flame-R10\02-Boot-R10.cmd -Serial $fb

3. 进入桌面（不用另等5分钟，脚本自带连续7分钟观察），确认声音、基本旋转正常，关闭相机/视频程序。
运行：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R10\Test-R10-Venus.ps1 -Serial FLAME618 -CandidateLockSHA 31a09baed185635465f37656eda5a2bb2c118dfb6442b28bfb66f205d031966a
按提示：ROOT（若要求，只一次）→ 自己打开相机预览5–8秒随后关掉，不录像/拍照 → 连续观察7分钟 → SENSORS按提示两次10秒测试 → VENUS456一次（满足稳定性门禁才加载）。
SENSORS：缓慢转动手机、盖住/露出距离及环境光传感器，自动记录真实值变化。气压无需大幅改变，专用传感器不声称已工作；自动亮度UI不测。
任何 STOP：不要重试或卸载，不要重刷；打包本次 VenusLogs/R10-Venus-* 文件夹以及最新 Flame-R10-Camera-*.txt 发回。若再次软重启，同样保留日志；不要先清 logcat。
PASS_NATIVE_VENUS_24 意味通过真实24帧原生硬件解码。Android MediaCodec/GCam硬解尚需后续接入验证。
若相机无帧，报告未证明，不视为相机修好。

4. 如需回退，在 A 槽 fastbootd 执行：
$fb = Get-OneFlameFastboot
.\Flame-R10\Restore-R9.cmd -Serial $fb -OldVendor .\Flame-R9\vendor_Flame_R23-F25-Camera-SSC-R9-DIAGNOSTIC.img
# 确认 RESTORE-R9 后返回原始引导；选 b 并使用原 Flame-R9 的 02-Boot-R9.cmd。
# 不混用 R10 RAM 与 R9 vendor。回退无需恢复物理 persist。
