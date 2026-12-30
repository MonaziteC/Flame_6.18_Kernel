#!/usr/bin/env python3
import hashlib,json,os,shutil,zipfile
from pathlib import Path as P
r=P(os.environ.get('FLAME_WORK_ROOT', str(P(__file__).resolve().parent))).resolve();s=r/'release';e=s/'evidence'
assert 'QEMU RAM KIT SMOKE PASS' in (r/'qemu-smoke/result.txt').read_text()
assert 'QEMU ASHMEM UAPI PASS' in (r/'qemu-uapi/result.txt').read_text()
report=json.loads((e/'BUILD.json').read_text())
report['qemu']='PASS: actual packed replacement ramdisk reached CI PID1 handoff, unchanged synthetic GPT disk; separate A64/A32 native ashmem/memfd/ioctl/mmap/FD-transfer probes passed. Android HAL/FMQueue, SSC registration and physical hardware not exercised.'
(e/'BUILD.json').write_text(json.dumps(report,indent=2)+'\n')
for name,src in [('QEMU-RAM-serial.txt','qemu-smoke/serial.txt'),('QEMU-RAM-result.txt','qemu-smoke/result.txt'),('QEMU-Ashmem-serial.txt','qemu-uapi/serial.txt'),('QEMU-Ashmem-result.txt','qemu-uapi/result.txt')]:
 shutil.copy2(r/src,e/name)
# Only share artifact names, public toolchain provenance and synthetic logs;
# no local host directory names or actual phone logs.
for p in (e/'config-diff.txt',e/'final-kernel-outputs.sha256'):
 text=p.read_text()
 text=text.replace(os.environ['FLAME_BASELINE_OUT'].rstrip('/')+'/','F18-baseline/')
 text=text.replace(str(r/'out')+'/','ashmem-out/')
 p.write_text(text)
text='''Flame V29 F18 + Coral / 原生 Rust ashmem 两阶段 RAM 实验包

适用：已解锁的 Pixel 4 非XL（flame），原 bootloader，当前槽 b，已正常安装原配套 F15d vendor。先保持原 F15d 不变验收新内核、音频回归，之后再在同一 RAM 内核下按主发布者独立说明测试 Camera vendor。本 ZIP 不含 vendor/system，不会刷写分区或切槽。loader、旧命令行和启动早期程序完全复用已经核验的旧引导包；只替换新 Image 及为新 KCFI/EXTENDED_MODVERSIONS 全量重编匹配的8个 ramdisk 模块。原包必须保留。没有改 probe/handoff9.h 和 research/flame-diagnostic/prepare.py，不改变 SELinux 策略。

本版实现：ACK 6.18.39 原生 Rust ashmem + memfd 共存、SSC 真实 board identity gate 修复、IMX363 失败时停止不安全 I2C、CAMSS 部分启动失败后逆向回退。编译工具链为官方 clang r596125 + Rust 1.91.1.p5。既有 F18 音频实现不改，不声称音频已经修好。不会自动加载 Venus、不会开启 IR/激光/Soli。

1. 解压到独立目录，确保 adb.exe、fastboot.exe 可被 01-Boot.cmd 找到。保留已有稳定包备用。
   当前已开机：
   .\\adb.exe devices -l
   .\\adb.exe -s FLAME618 reboot bootloader

2. 原 bootloader 中：
   Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
   .\\fastboot.exe devices
   .\\01-Boot.cmd
   原 Probe 会清除冲突的 ANDROID_SERIAL、检查真实设备、解锁与槽 b，以及两镜像 SHA；仅 RAM 引导。不执行 fastboot flash 或 set_active。

3. 桌面稳定后，普通 ADB shell（不要 adb root）：
   powershell -ExecutionPolicy Bypass -File .\\Test-FlameAshmemUapi.ps1 -ExpectedRelease "6.18.39-4k-g3dd93d5f1d92-dirty-ashmem-rust"
   发生成的唯一 Flame-Ashmem-UAPI-*.txt。请另外在原 F15d vendor 下确认之前能用的功能仍正常，普通铃声/媒体是否出声（使用正常音量）。此测试读写自己的匿名scratch，仅检测 A32/A64 ASHMEM/memfd ioctl、mmap、FD共享，不修改系统，不播放声音，也不代表HAL/FMQueue已通过。
   探针 SHA256: A64 5e9a486a275cf6c14ad41f9292b3ebb25b520177c6ca626417fdef91ca09020e；A32 ec254e9cffc60e863e848cce772caa1455f3ebad60974237cc65a0fd97ed1bf8。

   可单独测试普通后置广角实时预览，再运行现有只读采集：
   powershell -ExecutionPolicy Bypass -File .\\Collect-Camera-SSC.ps1 -AdbPath .\\adb.exe -Serial FLAME618
   发 Flame-camera-ssc-*.txt。若真机启动失败，保留最后日志及 pstore，立即停止、回到之前稳定RAM包。

真实云机本地全量 Image、DTB、所有 in-tree 模块及8个外置 RAM 模块，basic+extended CRC、CFI、布局校验均通过；QEMU实际新RAM盘PID1交接及 A64/A32共享内存接口测试均通过。QEMU不是Pixel硬件，不能代替实机摄像头/SSC/Soli、音频、SELinux/FMQueue验证。本包是工程候选，不宣称所有功能已修复。
'''
(s/'README.zh-CN.txt').write_bytes(b'\xef\xbb\xbf'+text.replace('\n','\r\n').encode())
def digest(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
paths=sorted(p for p in s.rglob('*') if p.is_file())
assert all(not p.is_symlink() for p in paths)
# Entire archive manifest, in addition to the two-image checksum manifest.
(s/'SHA256SUMS').write_text(''.join(digest(p)+'  '+p.relative_to(s).as_posix()+'\n' for p in paths))
z=r/'Flame-F18-Coral-Ashmem-Rust-RAM.zip'
with zipfile.ZipFile(z,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as f:
 for p in sorted(s.rglob('*')):
  if p.is_file():f.write(p,p.relative_to(s))
with zipfile.ZipFile(z) as f:
 assert f.testzip() is None
 for line in f.read('SHA256SUMS').decode().splitlines():
  h,n=line.split('  ',1);assert hashlib.sha256(f.read(n)).hexdigest()==h
 print('ZIP PASS',z.stat().st_size,digest(z))
print(json.dumps({'archive':z.name,'bytes':z.stat().st_size,'sha256':digest(z),'loader_sha256':report['loader_sha256'],'ram_sha256':report['boot_sha256'],'qemu':report['qemu']},indent=2))
