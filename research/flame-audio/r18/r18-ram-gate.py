#!/usr/bin/env python3
"""Offline R18 repack. Must be run only after reviewed source/DTB/config checks."""
import argparse,gzip,importlib.util,json,pathlib as p,struct,zlib
spec=importlib.util.spec_from_file_location('r12_gate',p.Path(__file__).resolve().parent/'../r12/r12-ram-gate.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
R17_ZIP='701316448c7ad63d3d36ab211a7e72578e547386c843c64e9db43df0626e3f5e'
R17_IMAGE='3aa03daf88c20ff2ac6de6c969103b2d554825ee78bc56c8a26d3690e14b4f9d'
R17_BOOT='714f511475f48f3f41a1fb60b3c7fc0a96bc09c08085ed32ef5e74cd600d8703'
R17_DTB='b030aa5aef718d7515178e6051bc97c98ef5789980c83ac06c949933442b6d40'
def main():
    a=argparse.ArgumentParser(description=__doc__)
    for k in ('r17-kit','src','out','qemu-log','source-manifest','dtb','kit','expected-config'):
        a.add_argument('--'+k,required=True,type=p.Path)
    a.add_argument('--reviewed-dtb-sha',required=True)
    args=a.parse_args()
    g.need(g.file_sha(args.r17_kit)==R17_ZIP,'unexpected R17 archive')
    sums=g.manifest(args.r17_kit)
    g.need(sums['1-loader.img']==g.R11_LOADER and sums['2-ram.img']==R17_BOOT,'unexpected baseline kit hashes')
    h,k,rd,dtb=g.split_boot(g.kit_read(args.r17_kit,'2-ram.img'));old=gzip.decompress(k)
    g.need(g.sha(old)==R17_IMAGE and g.sha(rd)==g.R10_RD and g.sha(dtb)==R17_DTB,'baseline content mismatch')
    raw=(args.out/'arch/arm64/boot/Image').read_bytes()
    g.need(raw[56:60]==b'ARM\x64','not ARM64')
    cfg=zlib.decompress(raw[raw.index(b'IKCFG_ST')+8:],31)
    g.need(cfg==(args.out/'.config').read_bytes()==args.expected_config.read_bytes(),'embedded or reviewed config mismatch')
    old_cfg=zlib.decompress(old[old.index(b'IKCFG_ST')+8:],31)
    g.need(cfg==old_cfg,'R18 must preserve exact R17 config')
    for opt in ('CONFIG_SECURITY_SELINUX=y','CONFIG_ARM64_4K_PAGES=y','CONFIG_MODVERSIONS=y','CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH=y','CONFIG_SND_SOC_QDSP6_FLAME_CALIBRATION_DMA=y','CONFIG_DRM_MSM=y','CONFIG_MFD_CS40L2X=y','# CONFIG_VIDEO_QCOM_VENUS is not set'):
        g.need(opt.encode() in cfg.splitlines(),'lost required config: '+opt)
    g.need(g.sha(raw)!=R17_IMAGE,'Image not rebuilt')
    g.need(b'flame_q6mvm_version.cvd_wire_abi\0' in raw and b'oem=0181/36/4/00011379\n\0' in raw and b'Flame CVD matched wire hdr=' in raw,'R18 exact read-only wire contract missing')
    g.need(b'CVD Version\0' in raw and b'Flame Native CORE V3 Ready\0' in raw and b'hw_platform\0' in raw,'missing genuine native HAL prerequisites')
    g.need(b'CONFIG_SND_SOC_QDSP6_FLAME_CVD_RESEARCH=y' in cfg.splitlines(),'CVD option not enabled')
    g.need(b'Flame AVCS R14' in raw and b'normal_init' in raw,'missing retained R14 protocol or R15 normal gate')
    g.need(b'cal_storage_abi' in raw and b'storage=%zu,%u read=%zu' in raw,'R16 native original-only storage capability missing')
    g.need(b'CONFIG_DRM_PANEL_LG_NT37280_FLAME_AOD=y' in cfg.splitlines(),'AOD must be enabled in combined R15')
    newdtb=args.dtb.read_bytes()
    g.need(newdtb==dtb and g.sha(newdtb)==args.reviewed_dtb_sha==R17_DTB,'R18 DTB unexpectedly changed')
    abi=g.abi(args.out,rd)
    g.qemu_evidence(args.qemu_log,g.sha(raw),g.sha(rd))
    # R18 includes two schema paths with a comma. Verify every reviewed
    # file explicitly, accepting only safe relative names and 104 entries.
    import re
    seen=set()
    for line in args.source_manifest.read_text('ascii').splitlines():
        match=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9_.+,/-]+)',line)
        g.need(match is not None,'invalid R18 source manifest')
        digest,name=match.groups();path=p.PurePosixPath(name)
        g.need(not path.is_absolute() and '..' not in path.parts and name not in seen,'unsafe or duplicate source path')
        g.need(g.file_sha(args.src/name)==digest,'source digest mismatch '+name)
        seen.add(name)
    sources=len(seen)
    g.need(sources==104,'R18 source manifest incomplete')
    g.need(not args.kit.exists(),'output kit exists');args.kit.mkdir(parents=True)
    ker=gzip.compress(raw,compresslevel=6,mtime=0)
    struct.pack_into('<I',h,8,len(ker));struct.pack_into('<I',h,1648,len(newdtb))
    h[576:608]=g.boot_id(ker,rd,b'',b'',newdtb)
    image=bytes(h)+g.pad(ker)+g.pad(rd)+g.pad(newdtb)
    _,k2,rd2,d2=g.split_boot(image)
    g.need(gzip.decompress(k2)==raw and rd2==rd and d2==newdtb,'repack payload mismatch')
    for n in ('1-loader.img','Probe.ps1'):
        (args.kit/n).write_bytes(g.kit_read(args.r17_kit,n))
    (args.kit/'2-ram.img').write_bytes(image)
    hashes={n:g.file_sha(args.kit/n) for n in ('1-loader.img','2-ram.img')}
    (args.kit/'SHA256SUMS').write_text(''.join(f'{v}  {n}\n' for n,v in hashes.items()),encoding='ascii')
    (args.kit/'README.md').write_text('# Flame V29 R18 native audio engineering RAM kit\n\nKeep the already verified matching R17 native-audio vendor unchanged, preserving R15 charge/AOD, and slot b. RAM boot only; do not flash the RAM kit, erase partitions or switch slots. Keep boot-v29-*.log. Follow the matching R18 wire-compatible native HAL and postboot normal audio instructions; no independent runtime proof of audible output.\n',encoding='utf-8')
    g.manifest(args.kit)
    print(json.dumps({'source_files':sources,'Image':g.sha(raw),'ramdisk':g.sha(rd),'DTB':g.sha(newdtb),**hashes,**abi,'QEMU':'fixture only'},indent=2))
if __name__=='__main__':main()
