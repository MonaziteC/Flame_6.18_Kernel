#!/usr/bin/env python3
"""Build the single boot-only overlay, no external programs or device activity. Never replaces R13."""
import argparse,json,os,struct,tempfile,zipfile
from pathlib import Path
from seal_hosts import baseline,dig,require,PFX,safezip
RAM='R14Touch/2-ram.img'
def once(s,old,new):
 require(s.count(old)==1,'unexpected original boot entry');return s.replace(old,new)
def mk(a):
 orig=baseline(a.base)
 require(not a.audit.is_symlink() and dig(a.audit.read_bytes())==a.audit_sha,'unreviewed audit')
 j=json.loads(a.audit.read_bytes());require(j['physical_pm_test']=='NOT_TESTED' and j['module_count']==j['full_btf_count']==len(j['module_sha256'])==108 and j['unchanged_cpio_records']==16 and j['cpio_differences']==['drivers/ftm5.ko'],'incomplete candidate ABI/CPIO audit')
 r=json.loads(orig['kit/REPACK-VERIFICATION.json']);l=json.loads(orig['release-lock.json']);require(j['original_loader_sha256']==l['kit']['1-loader.img']['sha256'] and j['reference_ram_sha256']==l['kit']['2-ram.img']['sha256'] and j['kernel_sha256']==r['kernel_sha256'] and j['dtb_sha256']==r['direct_dtb_sha256'] and j['vendor_sha256_unchanged']==l['vendor']['sha256'],'not the unchanged matched R13 set')
 require(not a.ram.is_symlink() and 0<a.ram.stat().st_size<=64*1024*1024,'invalid RAM input');raw=a.ram.read_bytes();newsha=dig(raw)
 require(newsha==j['candidate_ram_sha256'] and len(raw)==j['candidate_ram_bytes'] and newsha!=j['reference_ram_sha256'],'wrong fresh RAM image')
 boot=orig['Boot.ps1'].decode('utf-8-sig');keys=dig(orig['Common.ps1'])
 boot=once(boot,". (Join-Path $PSScriptRoot 'Common.ps1')","$commonFile=Join-Path $PSScriptRoot 'Common.ps1'\nif ((Get-FileHash -LiteralPath $commonFile -Algorithm SHA256).Hash.ToLowerInvariant() -cne '"+keys+"') { throw 'Wrong R13 support library; STOP.' }\n. $commonFile")
 anchor="    $kit=@(Get-KitGuards $lock)"
 repl=anchor+"""
    # Keep open guards on the exact original R13 pair and an additive R14 RAM file.
    $path=Join-Path $PSScriptRoot 'R14Touch/2-ram.img'
    $g=Open-ExactFile $path '__SHA__' __LENGTH__
    $kit+= [pscustomobject]@{ Path=$path; Hash='__SHA__'; Length=[long]__LENGTH__; Stream=$g }
"""
 boot=once(boot,anchor,repl.replace('__SHA__',newsha).replace('__LENGTH__',str(len(raw))))
 boot=once(boot,'$loader=$kit[0];$ram=$kit[1]','$loader=$kit[0];$ram=$kit[2]')
 boot=once(boot,'Exact local R13 kit verified','Exact R13 base and R14 FTM5 RAM-only candidate verified')
 boot=once(boot,'exact temporary R13 RAM image ONCE.','exact temporary R14 FTM5 RAM image ONCE; no partition flash.')
 require(boot.count('Invoke-Fastboot ') ==2 and 'Confirm-OriginalBootloader $device' in boot and '$ram=$kit[2]' in boot,'boot action count/guard')
 cmd=once(orig['02-Boot-R13.cmd'].decode('ascii'),'Boot.ps1','Boot-R14-Touch.ps1')
 msg=('R14 Touch PM：仅给已安装 R13 vendor_b 的 Pixel 4。不是出厂恢复包，也不改 vendor、boot 分区或槽位。\r\n'
      '解压到原 platform-tools，合并 Flame-R13。在原厂 bootloader 的 B 槽双击 Flame-R13\\02-Boot-R14-Touch.cmd；它只临时引导。原 R13 的 vendor 镜像文件和 kit 需仍在原目录以便核验，不用重刷。\r\n'
      '只替换 ftm5.ko，内核 release/notes 和 DT 均沿用 R13。测试真实 s2idle 睡眠时用实体电源键唤醒：这版不保证真休眠时触摸唤醒，也没有真机证明休眠已修复。\r\n'
      '开机后再按单独的 R14 Host 指南测试，不要对同一次启动重复加载 Venus。跑 R13 旧脚本不能代替单独的 Airbrush 检测或 awake Venus 测试。\r\n')
 public={k:j[k] for k in ('candidate_ram_bytes','candidate_ram_sha256','reference_ram_sha256','original_loader_sha256','kernel_sha256','dtb_sha256','vendor_sha256_unchanged','module_count','module_crc_count','full_btf_count','ftm5_crc_count','cpio_differences','unchanged_cpio_records','physical_pm_test')}
 public['ftm5_ko_sha256']=j['module_sha256']['ftm5.ko'];public['kernel_release_unchanged']=l['kernel_release'];public['ftm5_only']=True
 out={RAM:raw,'Boot-R14-Touch.ps1':boot.encode('ascii'),'02-Boot-R14-Touch.cmd':cmd.encode('ascii'),'R14Touch/README.txt':msg.encode('utf-8-sig'),'R14Touch/verified.json':(json.dumps(public,indent=2,sort_keys=True)+'\n').encode()}
 out['R14Touch/SHA256SUMS']=(''.join(dig(b)+'  '+n+'\n' for n,b in sorted(out.items()))).encode();require(not(set(orig)&set(out)),'base member collision')
 a.dest.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=a.dest.parent) as w:
  tmp=Path(w)/'candidate.zip'
  with zipfile.ZipFile(tmp,'x') as z:
   for n,b in sorted(out.items()):
    i=zipfile.ZipInfo(PFX+n,(2026,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
  with zipfile.ZipFile(tmp) as z:require(safezip(z)==out,'zip readback mismatch')
  os.link(tmp,a.dest)
 print(json.dumps({'zip_bytes':a.dest.stat().st_size,'zip_sha256':dig(a.dest.read_bytes()),'ram_sha256':newsha,'scope':'no flash, no on-device testing'}))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 for n in ('base','audit','ram','dest'):p.add_argument(n,type=Path)
 p.add_argument('--audit-sha',required=True)
 try:mk(p.parse_args())
 except (ValueError,OSError,KeyError) as e:raise SystemExit('STOP: '+str(e)) from None
