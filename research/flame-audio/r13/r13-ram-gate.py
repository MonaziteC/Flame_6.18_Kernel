#!/usr/bin/env python3
"""Offline R13 RAM pack: preserve R12 verified bytes except rebuilt Image and reviewed DTB."""
import argparse,gzip,importlib.util,json,pathlib as p,struct,zlib
spec=importlib.util.spec_from_file_location('r12_gate',p.Path(__file__).resolve().parents[1]/'r12/r12-ram-gate.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
R12_ZIP='dc6894861c42877863ce78122df992959355224b880b4fd6b953db247f8a798e'
R12_IMAGE='8401740bb71f04f36ebfdd3448d5b31ed8ff2febfe9af332692d2279f3f6d5d2'
R12_BOOT='b4cdb5ef6edb02219e771911aed0de5892271158af1bb59a508fee0800cc5b93'

def u32(b,i=0):return struct.unpack_from('>I',b,i)[0]
def cells(b):
    g.need(len(b)%4==0,'unaligned DT cells')
    return struct.unpack('>'+str(len(b)//4)+'I',b)
def fdt_parse(d):
    h=struct.unpack_from('>10I',d);g.need(h[0]==0xd00dfeed and h[1]<=len(d),'bad FDT header')
    s=d[h[2]:h[2]+h[9]];names=d[h[3]:h[3]+h[8]];i=0;stack=[];nodes={}
    while i<len(s):
        t=u32(s,i);i+=4
        if t==1:
            n=s.index(b'\0',i);nm=s[i:n].decode();i=(n+4)&~3
            path=('/'+nm if not stack else stack[-1].rstrip('/')+'/'+nm) if nm else '/'
            g.need(path not in nodes,'duplicate node');stack.append(path);nodes[path]={}
        elif t==2:stack.pop()
        elif t==3:
            n,o=struct.unpack_from('>2I',s,i);i+=8;name=names[o:names.index(b'\0',o)].decode()
            g.need(name not in nodes[stack[-1]],'duplicate property');nodes[stack[-1]][name]=s[i:i+n];i=(i+n+3)&~3
        elif t==4:pass
        elif t==9:break
        else:raise ValueError(t)
    g.need(not stack,'unbalanced DT node stack')
    refs={u32(v['phandle']):k for k,v in nodes.items() if 'phandle' in v}
    return nodes,refs

def dtb_gate(old,new):
    old,orefs=fdt_parse(old);new,nrefs=fdt_parse(new)
    g.need(set(new)-set(old)=={'/audio-calibration'} and not set(old)-set(new),'unexpected DT node difference')
    n=new['/audio-calibration'];g.need(n['status']==b'okay\0' and n['compatible']==b'google,flame-audio-calibration\0','calibration binding mismatch')
    prov,sid,mask=cells(n['iommus']);g.need((sid,mask)==(0x1b21,0) and nrefs[prov]=='/soc@0/iommu@15000000','owner SID/provider mismatch')
    core=nrefs[u32(n['google,apr-core'])];g.need(core.endswith('/glink-edge/apr/service@3') and new[core]['compatible']==b'qcom,q6core\0','CORE phandle mismatch')
    g.need(set(n)<= {'status','compatible','iommus','google,apr-core','phandle'},'unexpected owner DT property')
    def canon(name,v,nodes,refs):
        if name=='sound-dai':
            c=cells(v);out=[];i=0
            while i<len(c):
                dev=refs[c[i]];i+=1;count=u32(nodes[dev]['#sound-dai-cells']);args=c[i:i+count];g.need(len(args)==count,'invalid dai spec');i+=count;out.append((dev,args))
            return out
        if name.startswith('pinctrl-') or name=='memory-region':return [refs[x] for x in cells(v)]
        raise ValueError('unrecognized changed DT property '+name)
    g.need('/sound' in new and 'google,calibration-owner' in new['/sound'],'missing sound owner link')
    changes=[]
    for k,v in old.items():
        for prop in v.keys()|new[k].keys():
            a,b=v.get(prop),new[k].get(prop)
            if a==b:continue
            changes.append((k,prop))
            if k=='/sound' and prop=='google,calibration-owner':
                g.need(a is None and b is not None and len(b)==4 and nrefs[u32(b)]=='/audio-calibration','wrong sound owner reference')
            elif prop=='phandle':
                g.need(b is not None and nrefs[u32(b)]==k and ((a is None and k==core) or (a is not None and orefs[u32(a)]==k)),'unexpected phandle change')
            else:g.need(a is not None and b is not None and canon(prop,a,old,orefs)==canon(prop,b,new,nrefs),'changed effective DT property: '+k+':'+prop)
    print('DTB semantic PASS: one ordinary calibration node and sound link; unchanged other properties including dai@39; phandle changes',len(changes))

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for x in ('r12-kit','src','out','qemu-log','source-manifest','dtb','kit'):a.add_argument('--'+x,required=True,type=p.Path)
    args=a.parse_args();g.need(g.file_sha(args.r12_kit)==R12_ZIP,'unexpected R12 archive')
    sums=g.manifest(args.r12_kit);g.need(sums['1-loader.img']==g.R11_LOADER and sums['2-ram.img']==R12_BOOT,'unexpected baseline kit hashes')
    h,k,rd,dtb=g.split_boot(g.kit_read(args.r12_kit,'2-ram.img'));old=gzip.decompress(k)
    g.need(g.sha(old)==R12_IMAGE and g.sha(rd)==g.R10_RD and g.sha(dtb)==g.R11_DTB,'baseline content mismatch')
    raw=(args.out/'arch/arm64/boot/Image').read_bytes();g.need(raw[56:60]==b'ARM\x64','not ARM64')
    cfg=zlib.decompress(raw[raw.index(b'IKCFG_ST')+8:],31);oldcfg=zlib.decompress(old[old.index(b'IKCFG_ST')+8:],31)
    g.need(cfg==(args.out/'.config').read_bytes(),'embedded config mismatch')
    before,after=set(oldcfg.decode().splitlines()),set(cfg.decode().splitlines())
    allowed_add={'CONFIG_SND_SOC_QDSP6_FLAME_CALIBRATION_DMA=y'};allowed_remove={'# CONFIG_SND_SOC_QDSP6_FLAME_CALIBRATION_DMA is not set'}
    g.need(after-before==allowed_add and before-after<=allowed_remove,'unexpected R13 config difference: '+str((after-before,before-after)))
    g.need(b'Flame AVCS R13 Result\0' in raw and b'Flame AVCS R13 Command\0' in raw,'missing R13 controls')
    for bad in (b'Flame AVCS R12 Command\0',b'Flame Media Command\0'):g.need(bad not in raw,'old command exposed')
    newdtb=args.dtb.read_bytes();dtb_gate(dtb,newdtb)
    abi=g.abi(args.out,rd);g.qemu_evidence(args.qemu_log,g.sha(raw),g.sha(rd));sources=g.unchanged_source(args.src,args.source_manifest)
    g.need(not args.kit.exists(),'output kit exists');args.kit.mkdir(parents=True)
    ker=gzip.compress(raw,compresslevel=6,mtime=0);struct.pack_into('<I',h,8,len(ker));struct.pack_into('<I',h,1648,len(newdtb));h[576:608]=g.boot_id(ker,rd,b'',b'',newdtb)
    image=bytes(h)+g.pad(ker)+g.pad(rd)+g.pad(newdtb);_,k2,rd2,d2=g.split_boot(image);g.need(gzip.decompress(k2)==raw and rd2==rd and d2==newdtb,'repack payload mismatch')
    (args.kit/'1-loader.img').write_bytes(g.kit_read(args.r12_kit,'1-loader.img'));(args.kit/'2-ram.img').write_bytes(image);(args.kit/'Probe.ps1').write_bytes(g.kit_read(args.r12_kit,'Probe.ps1'))
    (args.kit/'README.md').write_text('# Flame V29 R13 internal RAM test\n\nOnly for non-XL Flame with existing compatible vendor and slot b. Use 01-Boot.cmd. Load both RAM stages, do not flash or switch slot. Keep boot-v29-*.log. This verifies V3 local calibration DMA and battery status; not speaker playback or AOD.\n',encoding='utf-8')
    hashes={n:g.file_sha(args.kit/n) for n in ('1-loader.img','2-ram.img')};(args.kit/'SHA256SUMS').write_text(''.join(f'{v}  {n}\n' for n,v in hashes.items()),encoding='ascii');g.manifest(args.kit)
    print(json.dumps({'source_files':sources,'Image':g.sha(raw),'ramdisk':g.sha(rd),'DTB':g.sha(newdtb),**hashes,**abi,'QEMU':'fixture only'},indent=2))
if __name__=='__main__':main()
