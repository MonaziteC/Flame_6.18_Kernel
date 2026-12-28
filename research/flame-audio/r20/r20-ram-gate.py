#!/usr/bin/env python3
"""Offline R20 repack. Must be run only after reviewed source/DTB/config checks."""
import argparse,gzip,importlib.util,json,pathlib as p,struct,zlib
import os
helper=p.Path(os.environ.get('FLAME_RAM_GATE_BASE',str(p.Path(__file__).resolve().parent.parent/'r12'/'r12-ram-gate.py')))
spec=importlib.util.spec_from_file_location('r12_gate',helper)
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
R19_ZIP='0df94fc3dad2313d8d6f577d0970f6d66bca9e4f2c665c3ee26a4f2837c21c54'
R19_IMAGE='d74366f31ebb237d05c3ed129fbf3e1f54661941252fb0190fb541a536d0dbf2'
R19_BOOT='8d501f1823265ac4ed1aec0735986ebf7d07da5dc859a8c3f4e5744fcc09a573'
R19_DTB='b030aa5aef718d7515178e6051bc97c98ef5789980c83ac06c949933442b6d40'
def main():
    a=argparse.ArgumentParser(description=__doc__)
    for k in ('r19-kit','src','out','qemu-log','source-manifest','dtb','kit','expected-config'):
        a.add_argument('--'+k,required=True,type=p.Path)
    a.add_argument('--reviewed-dtb-sha',required=True)
    args=a.parse_args()
    g.need(g.file_sha(args.r19_kit)==R19_ZIP,'unexpected R19 archive')
    sums=g.manifest(args.r19_kit)
    g.need(sums['1-loader.img']==g.R11_LOADER and sums['2-ram.img']==R19_BOOT,'unexpected baseline kit hashes')
    h,k,rd,dtb=g.split_boot(g.kit_read(args.r19_kit,'2-ram.img'));old=gzip.decompress(k)
    g.need(g.sha(old)==R19_IMAGE and g.sha(rd)==g.R10_RD and g.sha(dtb)==R19_DTB,'baseline content mismatch')
    raw=(args.out/'arch/arm64/boot/Image').read_bytes()
    g.need(raw[56:60]==b'ARM\x64','not ARM64')
    cfg=zlib.decompress(raw[raw.index(b'IKCFG_ST')+8:],31)
    g.need(cfg==(args.out/'.config').read_bytes()==args.expected_config.read_bytes(),'embedded or reviewed config mismatch')
    old_cfg=zlib.decompress(old[old.index(b'IKCFG_ST')+8:],31)
    g.need(cfg==old_cfg,'R20 must preserve exact R19 config')
    for opt in ('CONFIG_SECURITY_SELINUX=y','CONFIG_ARM64_4K_PAGES=y','CONFIG_MODVERSIONS=y','CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH=y','CONFIG_SND_SOC_QDSP6_FLAME_CALIBRATION_DMA=y','CONFIG_DRM_MSM=y','CONFIG_MFD_CS40L2X=y','# CONFIG_VIDEO_QCOM_VENUS is not set'):
        g.need(opt.encode() in cfg.splitlines(),'lost required config: '+opt)
    g.need(g.sha(raw)!=R19_IMAGE,'Image not rebuilt')
    g.need(b'flame_q6mvm_version.cvd_wire_abi\0' in raw and b'oem=0181/36/4/00011379\n\0' in raw and b'Flame CVD matched wire hdr=' in raw,'R20 exact read-only wire contract missing')
    g.need(b'flame_avcs_v3_transaction.reply_wire_abi\0' in raw and b'oem-v1/32;core=36/4,40/8;adm=40/8\n\0' in raw, 'R20 immutable response ABI missing')
    g.need(b'Flame normal clean standby retired generation=' in raw and b'Flame normal clean standby new generation=' in raw, 'R20 actual standby transition markers missing')
    g.need(b'flame_core_calibration_dma.cal_window_abi\0' in raw and b'stock-mask=29;start=0x10000000;end=0x1fffefff\n\0' in raw, 'R20 exact immutable DMA window identifier missing')
    g.need(b'Flame CAL mapped extent class=' in raw and b'Flame AVCS STOP diagnosis step=' in raw and b'Flame AVCS transfer stopped phase=' in raw, 'R20 real Stage5 safe diagnostics missing')
    g.need(b'Flame: physical USB session provider bound' in raw and b'Flame: physical USB session present=' in raw,'R20 actual USB producer missing')
    g.need(b'CVD Version\0' in raw and b'Flame Native CORE V3 Ready\0' in raw and b'hw_platform\0' in raw,'missing genuine native HAL prerequisites')
    g.need(b'CONFIG_SND_SOC_QDSP6_FLAME_CVD_RESEARCH=y' in cfg.splitlines(),'CVD option not enabled')
    g.need(b'Flame AVCS R14' in raw and b'normal_init' in raw,'missing retained R14 protocol or R15 normal gate')
    g.need(b'cal_storage_abi' in raw and b'storage=%zu,%u read=%zu' in raw,'R16 native original-only storage capability missing')
    g.need(b'CONFIG_DRM_PANEL_LG_NT37280_FLAME_AOD=y' in cfg.splitlines(),'AOD must be enabled in combined R15')
    newdtb=args.dtb.read_bytes()
    g.need(newdtb!=dtb and g.sha(newdtb)==args.reviewed_dtb_sha=='10c423ad1c7b4dbc5514f47d095e3f46168cb394f54bf87a8429542b544153af','R20 DTB must match independently validated USB candidate')
    abi=g.abi(args.out,rd)
    g.qemu_evidence(args.qemu_log,g.sha(raw),g.sha(rd))
    # R20 includes two schema paths with a comma. Verify every reviewed
    # file explicitly, accepting only safe relative names and 106 entries.
    import re
    seen=set()
    for line in args.source_manifest.read_text('ascii').splitlines():
        match=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9_.+,/-]+)',line)
        g.need(match is not None,'invalid R20 source manifest')
        digest,name=match.groups();path=p.PurePosixPath(name)
        g.need(not path.is_absolute() and '..' not in path.parts and name not in seen,'unsafe or duplicate source path')
        g.need(g.file_sha(args.src/name)==digest,'source digest mismatch '+name)
        seen.add(name)
    sources=len(seen)
    g.need(sources==106,'R20 source manifest incomplete')
    g.need(not args.kit.exists(),'output kit exists');args.kit.mkdir(parents=True)
    ker=gzip.compress(raw,compresslevel=6,mtime=0)
    struct.pack_into('<I',h,8,len(ker));struct.pack_into('<I',h,1648,len(newdtb))
    h[576:608]=g.boot_id(ker,rd,b'',b'',newdtb)
    image=bytes(h)+g.pad(ker)+g.pad(rd)+g.pad(newdtb)
    _,k2,rd2,d2=g.split_boot(image)
    g.need(gzip.decompress(k2)==raw and rd2==rd and d2==newdtb,'repack payload mismatch')
    for n in ('1-loader.img','Probe.ps1'):
        (args.kit/n).write_bytes(g.kit_read(args.r19_kit,n))
    (args.kit/'2-ram.img').write_bytes(image)
    hashes={n:g.file_sha(args.kit/n) for n in ('1-loader.img','2-ram.img')}
    (args.kit/'SHA256SUMS').write_text(''.join(f'{v}  {n}\n' for n,v in hashes.items()),encoding='ascii')
    (args.kit/'README.md').write_text('# Flame V29 R20 native audio engineering RAM kit\n\nKeep the already verified matching R17 native-audio vendor unchanged, preserving R15 charge/AOD, and slot b. RAM boot only; do not flash the RAM kit, erase partitions or switch slots. Keep boot-v29-*.log. Follow the matching R20 wire-compatible native HAL and postboot normal audio instructions; no independent runtime proof of audible output.\n',encoding='utf-8')
    g.manifest(args.kit)
    print(json.dumps({'source_files':sources,'Image':g.sha(raw),'ramdisk':g.sha(rd),'DTB':g.sha(newdtb),**hashes,**abi,'QEMU':'fixture only'},indent=2))
if __name__=='__main__':main()
