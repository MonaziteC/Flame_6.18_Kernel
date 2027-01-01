#!/usr/bin/env python3
"""Offline R13 RAM-boot variant: ONLY the FTM5 CPIO record may differ. No device operations."""
import argparse,hashlib,importlib.util,json,os,sys,tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from seal_hosts import baseline,dig,require
def digest(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def imp(p,pin,key):
 require(p.is_file() and not p.is_symlink() and digest(p)==pin,'wrong audited source: '+str(p))
 s=importlib.util.spec_from_file_location(key,p);m=importlib.util.module_from_spec(s);sys.modules[key]=m;s.loader.exec_module(m);return m
def run(a):
 orig=baseline(a.zip)
 stock=imp(a.stock,'381f5a56ba6ab98fcf2c2923a9c28a7dc3809b55ce8e2cda314fcae289bfb211','f25_stock')
 abi=imp(a.review/'independent-abi.py','939f93254025979841c6d3d7d78e8fb00b7748e584f8c3185e6b0be4917d3981','f25_abi')
 btf=imp(a.review/'validate-split-btf.py','fb24c70e29fbd11ce42372061605f2d9aa9c4662ddba71683fdb8e9c2b812f3c','f25_btf')
 v=json.loads(orig['kit/REPACK-VERIFICATION.json']);audit=json.loads(orig['evidence/r13-module-abi.json'])
 counts={};hashes={};base_rows={r['module']:r for r in audit['modules']}
 require(len(base_rows)==108 and audit['all_crc_records']==5829 and sum(len(list(d.rglob('*.ko'))) for d in (a.out,a.early,a.late))==108,'incomplete R13 module set')
 for name,key in [('.config','config_sha256'),('vmlinux','vmlinux_sha256'),('Module.symvers','module_symvers_sha256'),('arch/arm64/boot/Image.gz','image_gz_sha256')]:
  require(digest(a.out/name)==v['lock'][key],'wrong R13 kernel input '+name)
 require((a.out/'include/config/kernel.release').read_text().strip()==v['release'],'wrong R13 release')
 H,parts,offsets=stock.parse_boot(orig['kit/2-ram.img']);rr=stock.walk_cpio(stock.unpack_gzip(parts[1]))
 require(dig(parts[0])==v['kernel_sha256'] and parts[4]==orig['direct.candidate.dtb'] and dig(parts[1])==v['ramdisk_sha256'],'boot components do not match R13')
 replace=a.candidate is not None
 if replace:
  require(a.candidate.is_file() and not a.candidate.is_symlink() and a.candidate.stat().st_size<32*1024**2 and digest(a.candidate)==a.sha and a.sha!=base_rows['ftm5.ko']['sha256'],'substitute is not a distinct peer-reviewed .ko')
 else:require(a.sha is None and a.dest is None,'baseline mode never writes a RAM image')
 exp={}
 for d in (a.out,a.early,a.late):
  for line in (d/'Module.symvers').read_text().splitlines():
   crc,sym,prov,kind,*rest=line.split(); crc=int(crc,16)
   require(sym not in exp or exp[sym]==crc,'conflicting exported CRC');exp[sym]=crc
 sources={};old_imports=None
 for kind,root in [('in-tree',a.out),('early',a.early),('manual-gate',a.late)]:
  for p in sorted(root.rglob('*.ko')):
   n=p.name; row=base_rows[n];require(n not in sources and kind==row['kind'] and digest(p)==row['sha256'],'changed original module '+n)
   if replace and n=='ftm5.ko':
    old_imports=abi.parse(p)[2];p=a.candidate
   meta,secs,cs,unds=abi.parse(p);require((meta['name'],meta['depends'],meta['vermagic'],meta['scmversion'])==(row['name'],row['depends'],row['magic'],'g3dd93d5f1d92-dirty'),'identity/vermagic differs '+n)
   require(('.BTF' in secs,'.BTF.base' in secs)==(row['BTF'],row['BTF.base']),'BTF layout differs '+n)
   require(all(exp.get(s)==crc for s,crc in cs.items()) and unds<=cs.keys(),'unresolved/incorrect symbol '+n)
   require(p.read_bytes().endswith(b'~Module signature appended~\n')==row['signature_appended'],'signature policy differs '+n)
   if not (replace and n=='ftm5.ko'):require(len(cs)==row['crc_count'] and len(unds)==row['strong_undefined_count'],'import count mismatch '+n)
   if n=='ftm5.ko':new_imports=cs
   sources[n]=p;hashes[n]=digest(p);counts[n]=len(cs)
 require(set(sources)==set(base_rows),'missing/extra module(s)')
 with tempfile.TemporaryDirectory() as w:
  d=Path(w)
  for n,p in sources.items():
   if base_rows[n]['kind']=='early':(d/n).symlink_to(p.resolve())
  bt=btf.runner(NS(libbpf=a.libbpf,out=a.out,early=d,late=a.late))
 require(bt['modules']==108,'BTF audit incomplete')
 delta={'added':sorted(set(new_imports)-set(old_imports)),'removed':sorted(set(old_imports)-set(new_imports))} if replace else {'added':[],'removed':[]}
 proof={'scope':'offline R13 FTM5-only variant; no device operations','module_count':len(sources),'module_crc_count':sum(counts.values()),'ftm5_crc_count':counts['ftm5.ko'],'ftm5_crc_symbol_delta':delta,'full_btf_count':bt['modules'],'module_sha256':hashes,'kernel_sha256':dig(parts[0]),'dtb_sha256':dig(parts[4]),'reference_ram_sha256':dig(orig['kit/2-ram.img']),'original_loader_sha256':dig(orig['kit/1-loader.img']),'vendor_sha256_unchanged':json.loads(orig['release-lock.json'])['vendor']['sha256'],'physical_pm_test':'NOT_TESTED'}
 if replace:
  require(a.dest is not None and not a.dest.exists(),'specify new directory for audited offline candidate')
  early={n:sources[n].read_bytes() for n in stock.EARLY}
  ii=NS(modules=early)
  rd=stock.rebuild_ram(NS(records=rr),ii);new=stock.compose(H,[parts[0],rd,parts[2],parts[3],parts[4]])
  hh,pp,_=stock.parse_boot(new); rr2=stock.walk_cpio(stock.unpack_gzip(pp[1]))
  require([x for i,x in enumerate(pp) if i!=1]==[x for i,x in enumerate(parts) if i!=1],'unrelated boot section changed')
  require(all(hh[i]==H[i] for i in range(stock.PAGE) if not (16<=i<20 or 576<=i<596)),'unrelated boot header change')
  diff=[s.name for s,t in zip(rr,rr2,strict=True) if s.raw!=t.raw];require(diff==['drivers/ftm5.ko'],'unexpected CPIO diff: '+str(diff))
  x,y=next((s,t) for s,t in zip(rr,rr2) if s.name=='drivers/ftm5.ko');require(x.name==y.name and x.prefix==y.prefix and x.header[:54]+x.header[62:]==y.header[:54]+y.header[62:] and dig(y.body)==a.sha,'FTM5 record not paired')
  proof.update({'candidate_ram_sha256':dig(new),'candidate_ram_bytes':len(new),'cpio_differences':diff,'unchanged_cpio_records':len(rr)-1})
  a.dest.parent.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=a.dest.parent) as tmp:
   stage=Path(tmp)/'payload';stage.mkdir();(stage/'2-ram.img').write_bytes(new)
   require(digest(stage/'2-ram.img')==proof['candidate_ram_sha256'],'readback failure');(stage/'evidence.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n')
   # Publish by atomic hard-links to an exclusively created fresh directory only.
   a.dest.mkdir()
   for n in ('2-ram.img','evidence.json'):os.link(stage/n,a.dest/n)
 print(json.dumps(proof,indent=2,sort_keys=True))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('zip','stock','review','out','early','late'):p.add_argument(k,type=Path)
 p.add_argument('--libbpf',default='libbpf.so.1');p.add_argument('--candidate',type=Path);p.add_argument('--sha');p.add_argument('--dest',type=Path)
 try:run(p.parse_args())
 except (ValueError,OSError,KeyError) as e:raise SystemExit('STOP: '+str(e)) from None
