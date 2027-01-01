"""Make a single distinct file overlay on the R13 package. Offline, neither flash nor device access."""
from pathlib import Path
import tempfile,subprocess,os,sys,zipfile
from seal_hosts import safezip,require,dig,PFX,baseline
def build(basepath,ram_zip,host_zip,pwsh,dest):
 original=baseline(basepath);out={}
 for fp,pin in [(ram_zip,'21e902e5fd217aa239f2f444295cc44d6131056a2ac6033dd6c4add8c44a71f9'),(host_zip,'b555f022b92711cfebd8673e67f14165f84d886186fad4801e29eef7c1ef5efc')]:
  require(dig(fp.read_bytes())==pin,'staged ZIP differs '+str(fp))
  with zipfile.ZipFile(fp) as z: rows=safezip(z)
  require(not(set(rows)&set(out)) and not(set(rows)&set(original)),'colliding files')
  out.update(rows)
 note="""R14：一个增量包，两种用法。目标机 Pixel 4 / flame。此包不修改原 R13 文件。
解压到原有 platform-tools，合并 Flame-R13 文件夹。不要运行 01-Flash-R13.cmd；保持 R13 vendor 不变。不动 A/B 槽。

现在仍在 R13 桌面、不想重启：直接做下面第 1、2 步即可。这不会更换触屏驱动。
想同时测试触屏休眠候选：从原厂 bootloader、当前 B 槽运行 .\\Flame-R13\\02-Boot-R14-Touch.cmd。它先校验已保存的原 R13 vendor 和引导文件，再临时引导新 RAM，不刷任何分区。回到桌面可先检查物理电源键睡眠/唤醒、触控是否恢复；硬件正常不能仅由模块 ID 证明。不要用触摸代替电源键唤醒真实深睡。

1. Airbrush 先测，记得保留 JSON。只读取现有证据，不启用 PMIC 或 PCI：
py -3 .\\Flame-R13\\Check-Airbrush-Evidence.py --serial FLAME618
2. 关闭相机/视频应用，确保手机解锁并保持亮屏（约 7 分钟）；用已授权的 root ADB。只执行一次：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\Flame-R13\\Test-R14-Venus-Awake.ps1 -Serial FLAME618 -Reviewed

第 2 步分别测试 Venus 原生 24 帧和私有 Codec2 的实际解码；不是全局 Android MediaCodec。已有启动尝试标记请停止；不要删标记重跑。完成或停止后软件都会给出证据 ZIP 的路径。不要在 Venus 模块已加载后再补测 Airbrush；要先做第 1 步。
本包没有更换 F25 内核本体、R13 音频或 vendor。唯一更换的启动内容是 ftm5.ko；内核版本号与 R13 相同。自适应亮度、相机、全局解码、Airbrush 实体供电和休眠实测结果都不能从打包成功推断。
"""
 out['README-R14.zh-CN.txt']=note.replace('\n','\r\n').encode('utf-8-sig')
 out['R14-SHA256SUMS']=(''.join(dig(b)+'  '+n+'\n' for n,b in sorted(out.items()))).encode()
 require(len(out)==19,'unexpected release payload')
 with tempfile.TemporaryDirectory(dir=dest.parent) as w:
  tmp=Path(w)/'bundle.zip'
  with zipfile.ZipFile(tmp,'x') as z:
   for n,b in sorted(out.items()):
    i=zipfile.ZipInfo(PFX+n,(2026,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
  with zipfile.ZipFile(tmp) as z:require(z.testzip() is None and safezip(z)==out,'final readback mismatch')
  # Reparse actual packaged boot entry over an intact temporary original R13; no ADB/fastboot or vendor access.
  kit=Path(w)/'platform-tools'/'Flame-R13';kit.mkdir(parents=True)
  for n in ('Boot-R14-Touch.ps1','R14Touch/2-ram.img','Common.ps1','release-lock.json','kit/1-loader.img','kit/2-ram.img'):
   p=kit/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(out[n] if n in out else original[n])
  res=subprocess.run([str(pwsh),'-NoProfile','-NonInteractive','-File',str(kit/'Boot-R14-Touch.ps1'),'-CheckOnly'],env=dict(os.environ,HOME=w,POWERSHELL_TELEMETRY_OPTOUT='1'),text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=50)
  # Local legacy file required; expected negative is reached after all three kit hash guards. No device tool exists in temp area.
  require(res.returncode!=0 and 'Required file missing' in res.stdout and 'vendor_Flame' in res.stdout,'unexpected boot preflight behavior: '+res.stdout[-700:])
  with (kit/'R14Touch/2-ram.img').open('r+b') as f:f.seek(-1,2);f.write(b'\xff')
  res=subprocess.run([str(pwsh),'-NoProfile','-NonInteractive','-File',str(kit/'Boot-R14-Touch.ps1'),'-CheckOnly'],env=dict(os.environ,HOME=w,POWERSHELL_TELEMETRY_OPTOUT='1'),text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=50)
  require(res.returncode!=0 and 'Wrong exact size or SHA256' in res.stdout,'boot tamper guard failed')
  os.link(tmp,dest)
 print(f'PASS: {len(out)} additive entries; actual clean boot entry guards passed then stopped on intentionally missing local vendor; tampered RAM rejected before any USB. {dest.stat().st_size} bytes SHA256 {dig(dest.read_bytes())}')
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser(description=__doc__)
 for n in ('r13_zip','ram_zip','host_zip','pwsh','output'):p.add_argument(n,type=Path)
 a=p.parse_args();build(a.r13_zip,a.ram_zip,a.host_zip,a.pwsh,a.output.resolve())
