#!/usr/bin/env python3
"""Offline packaging only. No USB, fastboot, ADB, shell, or provisioned credentials used."""
import argparse,hashlib,json,os,re,tempfile,zipfile
from pathlib import Path
D=hashlib.sha256
BASE='6c70abbbe4d74e232bd6ade78bee3689eab372107c88374339ef08c3614106ba'
PFX='Flame-R13/'
VENUS={'Test-R14-Venus-Awake.ps1','R14Awake/SensorGuard.ps1','R14Awake/SensorIntegration.ps1','R14Awake/LocalCodec2.ps1','R14Awake/Probe-Venus.ps1'}
AIR={'Check-Airbrush-Evidence.py','r13_evidence_base.py','r13-reference.dtb'}
META='R14Host/'
def require(ok,msg):
 if not ok: raise ValueError(msg)
def dig(b): return D(b).hexdigest()
def safezip(z):
 names=z.namelist()
 require(len(names)==len(set(n.casefold() for n in names)),'duplicate/case-colliding ZIP member')
 for n in names:
  require(n.startswith(PFX) and all(x not in ('','.','..') and ':' not in x and '\\' not in x for x in n.split('/')),'invalid ZIP member')
 return {n[len(PFX):]:z.read(n) for n in names}
def baseline(path):
 require(not path.is_symlink() and path.is_file() and path.stat().st_size==28037306,'unexpected R13 baseline file')
 raw=path.read_bytes();require(dig(raw)==BASE,'R13 ZIP hash mismatch')
 import io
 with zipfile.ZipFile(io.BytesIO(raw)) as z: orig=safezip(z)
 require(len(orig)==37,'R13 entry count')
 lines=orig['SHA256SUMS'].decode('ascii').splitlines()
 require(len(lines)==36 and set(lines)=={dig(b)+'  '+n for n,b in orig.items() if n!='SHA256SUMS'},'R13 manifest differs')
 return orig
def manifest(raw):
 def unambiguous(pairs):
  o={}
  for k,v in pairs:require(k not in o,'duplicate receipt key');o[k]=v
  return o
 j=json.loads(raw,object_pairs_hook=unambiguous);require(set(j)=={'format','base_archive_sha256','files'} and j['format']==1 and j['base_archive_sha256']==BASE and set(j['files'])==VENUS|AIR,'wrong release-review receipt format/paths')
 require(all(isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) for x in j['files'].values()),'invalid peer digest');return j['files']
def take(root,n):
 target=root/n
 require(not root.is_symlink() and all(not p.is_symlink() for p in (target,*list(target.parents)[:len(n.split('/'))])) and target.is_file() and 0<target.stat().st_size<=2**22,'bad reviewed artifact: '+n)
 return target.read_bytes()
def pack(a):
 orig=baseline(a.base)
 if a.action=='verify-base':
  print('Exact original: 37 entries, 36 hashes verified; no device access.');return
 require(a.venus and a.airbrush and a.review and a.output,'provide both roots, external peer receipt and new output')
 require(not a.review.is_symlink() and 0<a.review.stat().st_size<=65536,'bad review receipt')
 rv=a.review.read_bytes(); pins=manifest(rv)
 extra={n:take(a.venus if n in VENUS else a.airbrush,n) for n in sorted(VENUS|AIR)}
 require(not (set(orig)&set(extra)) and all(dig(b)==pins[n] for n,b in extra.items()),'artifact differs from approved hash or shadows original')
 require(extra['r13-reference.dtb']==orig['direct.candidate.dtb'],'Airbrush reference is not the direct R13 DTB')
 extra[META+'REVIEW.json']=rv
 extra[META+'README.txt']=("""R14 主机端增量，只适用于已经启动的 Flame R13（F25）。这个包不含新内核，不刷 vendor，不改 A/B 槽。
在 Windows platform-tools 目录解压，让 ZIP 内的 Flame-R13 合并到现有同名目录。初次安装不会替换原 R13 文件。不必重新运行 Flash 或 Boot。
1. 先取 Airbrush 只读证据。不能在本次启动已尝试 Venus 或其模块已加载后混测：
py -3 .\\Flame-R13\\Check-Airbrush-Evidence.py --serial FLAME618
2. 然后退出所有相机和视频程序，解锁手机并在整个约 7 分钟的观测窗口保持亮屏。要求现有授权的 root ADB。只运行一次：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\Flame-R13\\Test-R14-Venus-Awake.ps1 -Serial FLAME618 -Reviewed
这两步不要求新的启动。若本次启动已经记录过 Venus 尝试，应停止，不要删除标记或卸载模块。Airbrush 输出是 JSON；未枚举 endpoint 不算检出芯片。命令不操作 PMIC 或打开 PCI。
Venus 会分别保存原生 24 帧/实际 firmware END 和私有 Codec2 结果，压缩证据在 Flame-R13\\VenusLogs。全局 MediaCodec 没有开启；本次不验证休眠或相机。若停止请保留 ZIP，不要为了通过而重跑。
""".replace('\n','\r\n')).encode('utf-8-sig')
 extra[META+'SHA256SUMS']=(''.join(dig(b)+'  '+n+'\n' for n,b in sorted(extra.items()))).encode('ascii')
 out={**(orig if a.action=='full' else {}),**extra}
 a.output.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=a.output.parent) as work:
  temp=Path(work)/'candidate.zip'
  with zipfile.ZipFile(temp,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
   for n,b in sorted(out.items()):
    i=zipfile.ZipInfo(PFX+n,(2026,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
  with zipfile.ZipFile(temp) as z:require(safezip(z)==out,'reopened ZIP differs')
  os.link(temp,a.output)
 print(json.dumps({'entries':len(out),'bytes':a.output.stat().st_size,'sha256':dig(a.output.read_bytes()),'published':False,'device_test':False}))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['verify-base','addon','full']);p.add_argument('base',type=Path)
 for n in ('venus','airbrush','review','output'):p.add_argument('--'+n,type=Path)
 try:pack(p.parse_args())
 except (OSError,ValueError,KeyError,zipfile.BadZipFile) as e:raise SystemExit('STOP: '+str(e)) from None
