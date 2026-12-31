Flame F25 R11 — SSC stability + native Venus + direct local Codec2 verification
本轮为实机验收候选。保留 F25 音频、马达、充电和现有 Android 系统；只写 vendor_b，RAM 引导，不刷 boot/system/persist，不动 A 槽 vendor。
原生 Venus 仍由测试脚本单次延迟枚举；Codec2 不注册到 Android 全局服务。通过原生 24 帧与真实 END 后，才执行一次真实本地 Codec2（现有授权 uid0 debug 域），验证 24 帧图像内容、PTS、EOS、释放和真实第二次 END；并发记录传感器与 SLPI。全局 MediaCodec/GCam 不声称已通过。自动亮度 UI 暂缓。

1. 将 ZIP 解压成原 platform-tools\Flame-R11，保留 Flame-R10 及其原始 vendor。
从原 platform-tools PowerShell：
Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R11\Flash.ps1 -BuildOnly -OldVendor .\Flame-R10\vendor_Flame_R23-F25-Camera-SSC-R10-RECOVERY-DIAGNOSTIC.img
若原 R10 vendor 在别处，替换路径。只接受原 R10 SHA256 7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4。
目标：Flame-R11\vendor_Flame_R23-F25-Camera-SSC-R11-OPTIONAL-C2-PROOF.img
目标 SHA256：de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419

2. 以下按阶段执行，错误即 STOP：
function Get-OneFlameFastboot {
    $d = @( .\fastboot.exe devices | Where-Object { $_ -match '\S' } )
    if ($LASTEXITCODE -ne 0 -or $d.Count -ne 1 -or $d[0] -notmatch '^([A-Za-z0-9_.:-]+)\s+fastboot\s*$') { throw 'STOP: expected one fastboot device' }
    $Matches[1]
}
.\adb.exe -s FLAME618 reboot bootloader
# 等 Android 原始 bootloader 显示：
$fb = Get-OneFlameFastboot
.\fastboot.exe -s $fb getvar product
# 必须为 flame。
.\fastboot.exe -s $fb set_active a
.\fastboot.exe -s $fb reboot fastboot
# 等 fastbootd 可识别：
$fb = Get-OneFlameFastboot
.\Flame-R11\01-Flash-R11.cmd -Serial $fb
# 确认 FLASH-F25-CAMSSC-R11-DIAGNOSTIC；仅写 vendor_b，返回原始 bootloader。
$fb = Get-OneFlameFastboot
.\fastboot.exe -s $fb set_active b
.\Flame-R11\02-Boot-R11.cmd -Serial $fb

3. 进桌面后立刻开始（无需额外等待5分钟），保持亮屏、关闭相机视频应用，不锁屏。只需一次 adb root：
.\adb.exe -s FLAME618 root
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R11\Test-R11-Venus.ps1 -Serial FLAME618 -Reviewed
脚本本地预检查及实际SSC基线通过后，先测原生24帧，再自动测真实本地Codec2，传感器观察并行持续。按 SENSORS 提示缓慢转动、覆盖/露出距离与环境光传感器。观察总窗口420秒，不额外重复等待。脚本自带失败及成功的证据 ZIP；请直接发送本次 ZIP。任何 STOP 都保留模块/marker，不要删文件、重试或卸载。
原生 PASS 不等同 Android 应用公开 MediaCodec；直接 C2 本地 PASS 也不等同公共服务已注册。传感器需真实事件和完整连续稳定窗口。
若确实只希望原生而不验证SSC/直接Codec2，选择 -Mode NativeOnly；默认 Joint 才能覆盖本次17/22验收目标。
可选 Camera2 真实预览：若仍有时间，在开始测试前安装 .\Flame-R11\Camera\FlameYuvProof.apk（adb install；正常相机权限），运行同一 Test-R11-Venus.ps1 时加 -ProcessedCamera，按提示只打开该探针应用并点击一次。默认不测相机，不影响17/22。GCam RAW/编码器不声称通过。

4. 如需回退，在 A 槽 fastbootd 执行：
$fb = Get-OneFlameFastboot
.\Flame-R11\Restore-R10.cmd -Serial $fb -OldVendor .\Flame-R10\vendor_Flame_R23-F25-Camera-SSC-R10-RECOVERY-DIAGNOSTIC.img
确认 RESTORE-R10 后返回原始 bootloader，选 b并使用原 Flame-R10 的 02-Boot-R10.cmd。不混用版本。
不恢复或修改物理 persist，不清除用户数据。
