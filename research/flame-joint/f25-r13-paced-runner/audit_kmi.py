#!/usr/bin/env python3
"""Check every imported symbol CRC of every R13 KO against the actual kernel/module exports; no module signing or loading."""
import argparse,hashlib,json,re,struct,subprocess,sys,zipfile
from pathlib import Path
from render_host import req,h,sha,ZIPS
from joint_pins import KERNEL
SUFFIX=' SMP preempt mod_unload modversions aarch64'
DEPS={'boot_watch.ko','flamelog.ko','ftm5.ko','i2c-qcom-geni.ko','max1720x_battery.ko','pm8941-pwrkey.ko','qcom_tsens.ko','rtc-pm8xxx.ko'}
def mod(raw):
    req(len(raw)>=64 and raw[:7]==b'\x7fELF\x02\x01\x01', 'not ELF64 LE')
    _,typ,mach,_,_,_,off,_,_,_,_,sz,count,names=struct.unpack_from('<16sHHIQQQIHHHHHH',raw)
    req((typ,mach)==(1,183) and sz==64 and 0<names<count and off+sz*count<=len(raw),'not AArch64 ET_REL')
    headers=[struct.unpack_from('<IIQQQQIIQQ',raw,off+i*sz) for i in range(count)]
    def data(t):
        req(t[1]==8 or t[4]+t[5]<=len(raw),'bad section bounds')
        return b'' if t[1]==8 else raw[t[4]:t[4]+t[5]]
    def s(tab,ix):
        req(ix<len(tab) and b'\0' in tab[ix:],'bad ELF string')
        return tab[ix:tab.index(b'\0',ix)].decode()
    ns=data(headers[names]);sects={s(ns,t[0]):(data(t),t) for t in headers}
    req('.modinfo' in sects and '.symtab' in sects and '__versions' in sects,'required module sections absent')
    mi=sects['.modinfo'][0].split(b'\0')
    def get(n):
        vals=[str(v[len(n)+1:],'ascii') for v in mi if v.startswith(n+b'=')];req(len(vals)==1,'ambiguous modinfo '+str(n));return vals[0]
    rawcrc=sects['__versions'][0];req(rawcrc and len(rawcrc)%64==0 and '__version_ext_names' not in sects and '__version_ext_crcs' not in sects,'missing/wrong basic CRC format')
    crcs={}
    for c,n in struct.iter_unpack('<Q56s',rawcrc):
        n=n.split(b'\x00')[0].decode('ascii');req(n and n not in crcs and c<2**32,'bad CRC record');crcs[n]=c
    symdata,header=sects['.symtab'];st=data(headers[header[6]]);req(header[9]==24 and not len(symdata)%24,'bad ELF symtab')
    undef=set();weak=set()
    for idx,info,_,sec,_,_ in struct.iter_unpack('<IBBHQQ',symdata):
        if not idx or sec:continue
        n=s(st,idx);bind=info>>4
        if bind==1:undef.add(n)
        if bind==2:weak.add(n)
    def btf(name):
        if name not in sects:return None
        b=sects[name][0];req(len(b)>=24,'truncated BTF')
        magic,ver,_,hlen,to,tn,so,sn=struct.unpack_from('<HBBIIIII',b)
        req(magic==0xeb9f and ver==1 and 24<=hlen<=len(b) and hlen+to+tn<=len(b) and hlen+so+sn<=len(b) and tn>0 and (sn>0 or (name=='.BTF' and '.BTF.base' in sects)),'invalid BTF')
        return {'bytes':len(b),'type_bytes':tn,'string_bytes':sn}
    return {'magic':get(b'vermagic'),'name':get(b'name'),'depends':get(b'depends'),'crc_count':len(crcs),'strong_undefined_count':len(undef),'weak_undefined':sorted(weak),'BTF':'.BTF' in sects,'BTF.base':'.BTF.base' in sects,'btf_sections':{n:btf(n) for n in ('.BTF','.BTF.base') if n in sects},'signature_appended':raw.endswith(b'~Module signature appended~\n')},crcs,undef
def run(orig,out,early,late,source_manifest,dest):
    req(not dest.exists() and not dest.is_symlink(),'new audit file only')
    req(sha(orig)==ZIPS['Flame-F25-R11-Joint-Codec2-Proof.zip'],'wrong original')
    with zipfile.ZipFile(orig) as z:prev=json.loads(z.read('Flame-R11/evidence/r11-module-abi.json'))
    req((out/'include/config/kernel.release').read_text().strip()==KERNEL and sha(out/'.config')==prev['config_sha256'],'wrong release or configuration')
    actual=out/'vmlinux';req(actual.is_file() and actual.stat().st_size>50*1024**2,'no final vmlinux')
    symbols={};providers={}
    for p in (out/'Module.symvers',early/'Module.symvers',late/'Module.symvers'):
        for line in p.read_text().splitlines():
            c,n,pr,*_=line.split();crc=int(c,16);req(n not in symbols or (symbols[n]==crc and providers[n]==pr),'conflicting symbol export '+n);symbols[n]=crc;providers[n]=pr
    old={r['module']:r for r in prev['modules']};req(len(old)==prev['module_count']==108,'wrong baseline module list');seen=set();rows=[]
    for kind,folder in [('in-tree',out),('early',early),('manual-gate',late)]:
        paths=list(folder.rglob('*.ko'))
        names={p.name for p in paths}
        req(len(names)==len(paths) and names=={n for n,r in old.items() if r['kind']==kind},'module-set mismatch '+kind)
        if kind=='early':req(names==DEPS,'wrong early module set')
        for p in sorted(paths):
            n=p.name; o=old[n];raw=p.read_bytes();info,crc,undefined=mod(raw)
            req(info['magic']==KERNEL+SUFFIX and info['depends']==o['depends'] and info['name']==o['name'] and info['signature_appended']==o['signature_appended'] and info['BTF']==o['BTF'] and info['BTF.base']==o['BTF.base'],'changed metadata: '+n)
            for k,v in crc.items():req(symbols.get(k)==v,'CRC mismatch '+n+':'+k)
            req(undefined<=set(crc),'unversioned strong undefined symbols '+n+' '+','.join(sorted(undefined-set(crc))))
            info.update(kind=kind,module=n,sha256=h(raw));req(n not in seen,'duplicate module');seen.add(n);rows.append(info)
    req(seen==set(old),'incomplete module set')
    ext=[r for r in rows if r['kind']!='in-tree'];report={'release':KERNEL,'previous_release':prev['release'],'all_crc_records':sum(r['crc_count'] for r in rows),'external_count':len(ext),'external_crc_records':sum(r['crc_count'] for r in ext),'module_count':len(rows),'source_manifest_sha256':sha(source_manifest),'config_sha256':sha(out/'.config'),'vmlinux_sha256':sha(actual),'module_symvers_sha256':sha(out/'Module.symvers'),'hardware_module_load_not_tested':True,'modules':rows}
    # Changed CRC counts or exports merit examination, not a forged old result.
    with dest.open('x') as f:json.dump(report,f,sort_keys=True,indent=2);f.write('\n')
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for n in ('orig','out','early','late','source_manifest','report'):a.add_argument(n,type=Path)
    v=a.parse_args();run(v.orig,v.out,v.early,v.late,v.source_manifest,v.report)
