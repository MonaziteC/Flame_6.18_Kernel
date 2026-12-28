#!/usr/bin/env python3
"""Offline R15 repack. Must be run only after reviewed source/DTB/config checks."""
import argparse,gzip,importlib.util,json,pathlib as p,struct,zlib
spec=importlib.util.spec_from_file_location('r12_gate',p.Path(__file__).resolve().parents[1]/'r12/r12-ram-gate.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
R15_ZIP='6b7c71c172fced980b9fadf163ece863937f71a10281d3962a1d1c38ba58caf2'
R15_IMAGE='608ddfd28baf7a507c22a5606344f3b326279f1e1a8d48d2a1b9badb18e76deb'
R15_BOOT='fa5f0238e8fd79e2a1eefca2b4db86c3c9434461ad44bcd50545486f09cde4d9'
R15_DTB='979fc5a6db7246164550792a22793cc5ccf2b17b8839b325378016b4e9d01a1b'
def main():
    a=argparse.ArgumentParser(description=__doc__)
    for k in ('r15-kit','src','out','qemu-log','source-manifest','dtb','kit','expected-config'):
        a.add_argument('--'+k,required=True,type=p.Path)
    a.add_argument('--reviewed-dtb-sha',required=True)
    args=a.parse_args()
    g.need(g.file_sha(args.r15_kit)==R15_ZIP,'unexpected R15 archive')
    sums=g.manifest(args.r15_kit)
    g.need(sums['1-loader.img']==g.R11_LOADER and sums['2-ram.img']==R15_BOOT,'unexpected baseline kit hashes')
    h,k,rd,dtb=g.split_boot(g.kit_read(args.r15_kit,'2-ram.img'));old=gzip.decompress(k)
    g.need(g.sha(old)==R15_IMAGE and g.sha(rd)==g.R10_RD and g.sha(dtb)==R15_DTB,'baseline content mismatch')
    raw=(args.out/'arch/arm64/boot/Image').read_bytes()
    g.need(raw[56:60]==b'ARM\x64','not ARM64')
    cfg=zlib.decompress(raw[raw.index(b'IKCFG_ST')+8:],31)
    g.need(cfg==(args.out/'.config').read_bytes()==args.expected_config.read_bytes(),'embedded or reviewed config mismatch')
    for opt in ('CONFIG_SECURITY_SELINUX=y','CONFIG_ARM64_4K_PAGES=y','CONFIG_MODVERSIONS=y','CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH=y','CONFIG_SND_SOC_QDSP6_FLAME_CALIBRATION_DMA=y','CONFIG_DRM_MSM=y','CONFIG_MFD_CS40L2X=y','# CONFIG_VIDEO_QCOM_VENUS is not set'):
        g.need(opt.encode() in cfg.splitlines(),'lost required config: '+opt)
    g.need(g.sha(raw)!=R15_IMAGE,'Image not rebuilt')
    g.need(b'Flame AVCS R14' in raw and b'normal_init' in raw,'missing retained R14 protocol or R15 normal gate')
    g.need(b'CONFIG_DRM_PANEL_LG_NT37280_FLAME_AOD=y' in cfg.splitlines(),'AOD must be enabled in combined R15')
    newdtb=args.dtb.read_bytes()
    g.need(newdtb==dtb and g.sha(newdtb)==args.reviewed_dtb_sha,'compiled DTB differs from independently reviewed DTB')
    abi=g.abi(args.out,rd)
    g.qemu_evidence(args.qemu_log,g.sha(raw),g.sha(rd))
    sources=g.unchanged_source(args.src,args.source_manifest)
    g.need(not args.kit.exists(),'output kit exists');args.kit.mkdir(parents=True)
    ker=gzip.compress(raw,compresslevel=6,mtime=0)
    struct.pack_into('<I',h,8,len(ker));struct.pack_into('<I',h,1648,len(newdtb))
    h[576:608]=g.boot_id(ker,rd,b'',b'',newdtb)
    image=bytes(h)+g.pad(ker)+g.pad(rd)+g.pad(newdtb)
    _,k2,rd2,d2=g.split_boot(image)
    g.need(gzip.decompress(k2)==raw and rd2==rd and d2==newdtb,'repack payload mismatch')
    for n in ('1-loader.img','Probe.ps1'):
        (args.kit/n).write_bytes(g.kit_read(args.r15_kit,n))
    (args.kit/'2-ram.img').write_bytes(image)
    hashes={n:g.file_sha(args.kit/n) for n in ('1-loader.img','2-ram.img')}
    (args.kit/'SHA256SUMS').write_text(''.join(f'{v}  {n}\n' for n,v in hashes.items()),encoding='ascii')
    g.manifest(args.kit)
    print(json.dumps({'source_files':sources,'Image':g.sha(raw),'ramdisk':g.sha(rd),'DTB':g.sha(newdtb),**hashes,**abi,'QEMU':'fixture only'},indent=2))
if __name__=='__main__':main()
