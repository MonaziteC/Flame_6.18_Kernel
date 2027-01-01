#!/usr/bin/env python3
"""Check every imported symbol CRC of every R13 KO against the actual kernel/module exports; no module signing or loading."""
import argparse,hashlib,json,mmap,re,struct,subprocess,sys,zipfile
from pathlib import Path
from render_host import req,h,sha,ZIPS
from joint_pins import KERNEL
SUFFIX=' SMP preempt mod_unload modversions aarch64'
DEPS={'boot_watch.ko','flamelog.ko','ftm5.ko','i2c-qcom-geni.ko','max1720x_battery.ko','pm8941-pwrkey.ko','qcom_tsens.ko','rtc-pm8xxx.ko'}
def kernel_btf(path):
    """Actual linked base BTF type table (index 0 = void), for the one zero-string module."""
    with path.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as r:
        h=struct.unpack_from('<16sHHIQQQIHHHHHH',r)
        off,sz,num,names=h[6],h[11],h[12],h[13]
        req(h[0][:7]==b'\x7fELF\x02\x01\x01' and h[1:3]==(3,183) and sz==64 and 0<names<num and off+sz*num<=len(r),'invalid final ELF')
        hs=[struct.unpack_from('<IIQQQQIIQQ',r,off+i*sz) for i in range(num)]
        def sec(t):
            req(t[1]!=8 and t[4]+t[5]<=len(r),'invalid final ELF section')
            return r[t[4]:t[4]+t[5]]
        n=sec(hs[names]);matches=[t for t in hs if t[0]<len(n) and n[t[0]:n.index(b'\0',t[0])]==b'.BTF'];req(len(matches)==1,'missing/ambiguous final ELF BTF')
        b=sec(matches[0])
    magic,ver,flags,hlen,to,tn,so,sn=struct.unpack_from('<HBBIIIII',b)
    req(magic==0xeb9f and ver==1 and flags==0 and hlen==24 and to==0 and so==tn and tn>0 and sn>0 and hlen+so+sn==len(b),'invalid kernel base BTF layout')
    st=b[hlen+so:];req(st[:1]==b'\0' and st[-1:]==b'\0','invalid kernel BTF strings')
    q=hlen;end=hlen+tn;out=[None]
    while q<end:
        req(q+12<=end,'truncated kernel BTF type')
        name,info,ty=struct.unpack_from('<III',b,q);kind=(info>>24)&31;v=info&0xffff
        lengths={1:4,2:0,3:12,4:12*v,5:12*v,6:8*v,7:0,8:0,9:0,10:0,11:0,12:0,13:8*v,14:4,15:12*v,16:0,17:4,18:0,19:12*v}
        req(kind in lengths and name<sn and q+12+lengths[kind]<=end,'invalid kernel BTF type')
        out.append((kind,ty,name));q+=12+lengths[kind]
    req(q==end,'invalid kernel BTF final extent')
    return out,st

def check_kheaders_split(b,base,crc_count):
    # R11 already used valid split BTF without local strings or .BTF.base for this
    # special module. The R13 new link has an anonymous ARRAY of const-qualified
    # base modversion_info, with base int as the index, matching __versions exactly.
    # Require the real paired vmlinux type table and reject all other zero-string cases.
    req(base is not None and len(b)==60 and struct.unpack_from('<HBBIIIII',b)==(0xeb9f,1,0,24,0,36,36,0),'unexpected kheaders split BTF layout')
    types,strings=base;first_id=len(types)
    a=struct.unpack_from('<6I',b,24);c=struct.unpack_from('<3I',b,48)
    req(a[:4]==(0,3<<24,0,first_id+1) and a[5]==crc_count and c[:2]==(0,10<<24),'invalid kheaders ARRAY/CONST')
    def match(id,k,size,n):
        req(0<id<first_id,'kheaders unresolved base BTF type')
        kind,width,off=types[id];req(kind==k and width==size and strings[off:strings.index(b'\0',off)]==n,'kheaders incompatible base BTF type')
    match(a[4],1,4,b'int');match(c[2],4,64,b'modversion_info')
    return {'base_type_count_with_void':first_id,'array_id':first_id,'const_id':first_id+1,'array_elements':a[5],'index_base_type_id':a[4],'element_base_type_id':c[2]}

def mod(raw,base_btf=None):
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
        req(magic==0xeb9f and ver==1 and 24<=hlen<=len(b) and hlen+to+tn<=len(b) and hlen+so+sn<=len(b) and tn>0,'invalid BTF')
        result={'bytes':len(b),'type_bytes':tn,'string_bytes':sn}
        if sn==0 and not (name=='.BTF' and '.BTF.base' in sects):
            req(name=='.BTF' and get(b'name')=='kheaders','invalid zero-string BTF')
            result['paired_base_validation']=check_kheaders_split(b,base_btf,len(crcs))
        return result
    return {'magic':get(b'vermagic'),'name':get(b'name'),'depends':get(b'depends'),'crc_count':len(crcs),'strong_undefined_count':len(undef),'weak_undefined':sorted(weak),'BTF':'.BTF' in sects,'BTF.base':'.BTF.base' in sects,'btf_sections':{n:btf(n) for n in ('.BTF','.BTF.base') if n in sects},'signature_appended':raw.endswith(b'~Module signature appended~\n')},crcs,undef
def run(orig,out,early,late,source_manifest,dest):
    req(not dest.exists() and not dest.is_symlink(),'new audit file only')
    req(sha(orig)==ZIPS['Flame-F25-R11-Joint-Codec2-Proof.zip'],'wrong original')
    with zipfile.ZipFile(orig) as z:prev=json.loads(z.read('Flame-R11/evidence/r11-module-abi.json'))
    req((out/'include/config/kernel.release').read_text().strip()==KERNEL and sha(out/'.config')==prev['config_sha256'],'wrong release or configuration')
    actual=out/'vmlinux';req(actual.is_file() and actual.stat().st_size>50*1024**2,'no final vmlinux')
    base_btf=kernel_btf(actual)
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
            n=p.name; o=old[n];raw=p.read_bytes();info,crc,undefined=mod(raw,base_btf)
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
