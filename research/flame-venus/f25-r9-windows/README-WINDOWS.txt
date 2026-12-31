Flame F25 R9 联合诊断实验（不是正式稳定版）
===============================================
保留 R7/R8 原镜像和 RAM 启动套件。R9 仅在 R7 基线上更换四项相机库，
恢复原 R7 codec XML；绝不通过禁用 GCam 硬件编解码规避问题。
本版没有宣称 GCam、RAW 或 Venus 硬解已通过真实手机验收。
诊断 HAL 不声明 Android RAW capability、不保存 RAW 照片。
本包模板必须由研发方完成、锁定且核验最终 RAM/loader 才允许执行；
缺少或失配最终 release-lock.json 时停止，不应自行改哈希绕过。

R7 原始 vendor：be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53
R8 原始 vendor：22a7835cc9990e2847331b698c2ddf7f8ee7c6a85288d9fe32d178a12fceac24
R9 唯一目标：f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9
三者 raw 均 941215744 字节。构建不刷写手机、不改任何原镜像。

一、离线生成 R9
将完整最终包解压到现有 platform-tools\Flame-R9，
不要覆盖 Flame-R7、Flame-R8 文件夹。打开 platform-tools 的 PowerShell，
至少保留 1.1 GB 可用磁盘空间，下面仅选择当前版本对应的一条命令。

Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue

如果已有 R8 原镜像（推荐，当前测试基线）：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R9\Flash.ps1 -BuildOnly -OldVendor .\Flame-R8\vendor_Flame_R23-F25-Camera-SSC-R8.img

如果仅保留 R7 原镜像（等效备选）：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Flame-R9\Flash.ps1 -BuildOnly -OldVendor .\Flame-R7\vendor_Flame_R23-F25-Camera-SSC-R7.img

如果原镜像在别的位置，替换为实际完整路径（含空格请用引号）；
也可以省略 -OldVendor 按提示拖入原始 .img。错误 SHA/旧 sparse 镜像
绝不接受。成功输出唯一 R9 target：
.\Flame-R9\vendor_Flame_R23-F25-Camera-SSC-R9-DIAGNOSTIC.img

核实：
Get-FileHash -Algorithm SHA256 .\Flame-R9\vendor_Flame_R23-F25-Camera-SSC-R9-DIAGNOSTIC.img

二、仅一次写 vendor_b
以下逐行执行。任何命令错误都立即停止，不要继续后面的命令。
同时只连接这台 Pixel 4 Flame，勿连接其它 ADB 或 fastboot 设备。
首先清理旧 serial，确认当前 Android 设备序列：
Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
.\adb.exe devices -l

这台移植系统日志中 Android ADB serial 是 FLAME618；
若本次实际列表显示不同 serial，请先核对确是自己的唯一 Flame，
然后替换以下命令中的 Android serial。不要将 FLAME618 当 fastboot serial。

.\adb.exe -s FLAME618 reboot bootloader
if ($LASTEXITCODE -ne 0) { throw 'STOP: adb reboot failed' }

等待原厂 bootloader 出现，再运行下面这个只读辅助函数一次。
它只读取唯一 fastboot 设备，不依赖 Android serial：

function Get-OneFlameFastboot {
    $lines = @(.\fastboot.exe devices | Where-Object { $_ -match '\S' })
    if ($LASTEXITCODE -ne 0 -or $lines.Count -ne 1 -or $lines[0] -notmatch '^([A-Za-z0-9_.:-]+)\s+fastboot\s*$') { throw 'STOP: expected exactly one fastboot device' }
    $Matches[1]
}

$fb = Get-OneFlameFastboot
.\fastboot.exe -s $fb getvar product
if ($LASTEXITCODE -ne 0) { throw 'STOP: product query failed' }

必须看到 product: flame（不是 coral），并确认是原厂 bootloader。
A 槽作为安全恢复槽，只更改 active slot 选择，不写 A 的分区。

.\fastboot.exe -s $fb set_active a
if ($LASTEXITCODE -ne 0) { throw 'STOP: selecting A failed' }
.\fastboot.exe -s $fb reboot fastboot
if ($LASTEXITCODE -ne 0) { throw 'STOP: entering fastbootd failed' }

等待 fastbootd 出现。重新获取 fastboot serial（可能和之前不同）。
$fb = Get-OneFlameFastboot
.\fastboot.exe -s $fb getvar is-userspace
if ($LASTEXITCODE -ne 0) { throw 'STOP: fastbootd query failed' }

必须看到 is-userspace: yes。然后：
.\Flame-R9\01-Flash-R9.cmd -Serial $fb
if ($LASTEXITCODE -ne 0) { throw 'STOP: R9 flash unsuccessful; do not boot R9' }

脚本重新确认唯一设备、product flame、unlocked yes、当前槽 A、fastbootd、
vendor_b 的 logical=yes 和准确分区尺寸，再验证镜像/新 RAM 锁。
阅读显示的目标和 SHA，只手工输入一次：
FLASH-F25-CAMSSC-R9-DIAGNOSTIC

脚本仅执行一次 fastboot -s <当前序列> flash vendor_b <唯一目标>。
成功才返回原厂 bootloader；不自动切换 slot、不写 vendor_a、system、
boot、persist 或其它分区（不执行 flash super）；失败绝不重试/继续。
如返回 bootloader 失败但面对 vendor 已成功写入提示，手工停在恢复环境，
不要盲目再次刷写。确认实际状态后再执行后续步骤。

三、临时 RAM 引导（只在上一步成功后）
等待原厂 bootloader：
$fb = Get-OneFlameFastboot
.\fastboot.exe -s $fb set_active b
if ($LASTEXITCODE -ne 0) { throw 'STOP: selecting B failed' }
.\Flame-R9\02-Boot-R9.cmd -Serial $fb
if ($LASTEXITCODE -ne 0) { throw 'STOP: R9 RAM boot failed' }

脚本严格验证匹配的最终新 RAM SHA、原 loader SHA、原厂 bootloader、
product flame、unlocked yes、slot b、is-userspace no。只临时 fastboot boot
loader，重新识别唯一 U-Boot serial，确认 U-Boot 后发送一次 RAM image。
U-Boot serial 未必与 Android 或原厂 bootloader 相同；全程仅连接本机，
不要切换 USB 设备。如已确知实际 U-Boot serial，可通过 -LoaderSerial 指定，
不匹配即停止（勿猜 FLAME618）。
不刷 boot 分区、不自动加载实验硬解模块，也不自动打开相机。
若 U-Boot 未出现或有错误，第二镜像不发送；停止并保留所有文件。
进桌面后按单独的 R9 实测流程，先检查声音/传感器，再进行相机诊断。

四、回退只恢复原 R7 或 R8 vendor_b（两种任选当前原件）
若 R9 不正常，从原厂 bootloader 按上面的方式选 A 并进入 fastbootd。
重新获取 $fb，并选择下列一条。不要两条都执行：

.\Flame-R9\Restore-R8.cmd -Serial $fb -OldVendor .\Flame-R8\vendor_Flame_R23-F25-Camera-SSC-R8.img
或
.\Flame-R9\Restore-R7.cmd -Serial $fb -OldVendor .\Flame-R7\vendor_Flame_R23-F25-Camera-SSC-R7.img

按实际选择输入 RESTORE-R8 或 RESTORE-R7。要求对应原 raw SHA 与长度
完全一致，只有一次 vendor_b 写入，不覆盖原镜像，不回写物理 persist。
成功才返回原厂 bootloader。若恢复失败，留在恢复环境，不继续。
若 R9 最终锁本身损坏，保留已知良好的旧版原始恢复工具，不绕过本版锁。

R7、R8 均配合原 R7 kit，不可混配 R9 RAM。成功恢复后：
$fb = Get-OneFlameFastboot
.\fastboot.exe -s $fb set_active b
if ($LASTEXITCODE -ne 0) { throw 'STOP: selecting B failed' }

核对原 R7 kit：
(Get-FileHash -Algorithm SHA256 .\Flame-R7\kit\1-loader.img).Hash.ToLower()
应为 0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc
(Get-FileHash -Algorithm SHA256 .\Flame-R7\kit\2-ram.img).Hash.ToLower()
应为 4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8

.\Flame-R7\02-Boot-R7.cmd
