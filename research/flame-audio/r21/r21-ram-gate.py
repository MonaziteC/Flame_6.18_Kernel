#!/usr/bin/env python3
"""R21: combine the rebuilt ACK Image and pinned R20 RAM baseline. Never writes a device."""
import argparse, importlib.util, gzip, hashlib, json, re, struct, zlib
from pathlib import Path

def main():
 a=argparse.ArgumentParser(description=__doc__)
 for opt in ('base-gate','r20-kit','src','out','qemu-log','source-manifest','kit','expected-config'):
  a.add_argument('--'+opt,type=Path,required=True)
 v=a.parse_args()
 spec=importlib.util.spec_from_file_location('ram_tools',v.base_gate);g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
 check=g.need
 check(g.file_sha(v.r20_kit)=='29bf971deab44f3cf62eaf3cc6c212faec3c8dbd1e3c73f81fd14955c3a341f2','R20 complete archive mismatch')
 base=g.manifest(v.r20_kit);check(base=={'1-loader.img':g.R11_LOADER,'2-ram.img':'24c935620583eeb911abb4c23b6f8dac8601359e7daa23a9d14a9469db74144d'},'R20 baseline image hashes differ')
 h,old,rd,dt=g.split_boot(g.kit_read(v.r20_kit,'2-ram.img'))
 old=gzip.decompress(old)
 check(g.sha(old)=='98bc1ed9f660c061af7206a2f0807ec42bbf3cd40c54c18013f69855fc1b9414' and g.sha(rd)==g.R10_RD,'R20 Image/ramdisk mismatch')
 check(g.sha(dt)=='10c423ad1c7b4dbc5514f47d095e3f46168cb394f54bf87a8429542b544153af' and dt==(v.out/'arch/arm64/boot/dts/qcom/sm8150-google-flame.dtb').read_bytes(),'compiled DTB does not match exact R20 USB DTB')
 image=(v.out/'arch/arm64/boot/Image').read_bytes()
 check(g.sha(image)!=g.sha(old) and image[56:60]==b'ARM\x64','image not rebuilt for ARM64')
 def kcfg(raw):return zlib.decompress(raw[raw.index(b'IKCFG_ST')+8:],31)
 before=kcfg(old);kconfig=kcfg(image)
 chk=b'# CONFIG_SND_VERBOSE_PROCFS is not set\n'; val=b'CONFIG_SND_VERBOSE_PROCFS=y\n'
 check(before.count(chk)==1 and kconfig==before.replace(chk,val)==v.expected_config.read_bytes()==(v.out/'.config').read_bytes(),'config must differ only by standard ALSA status observability')
 required=(b'Flame Safe Speaker ABI\0',b'Flame SAFE 514 right on left off dual VI readback PASS',b'Flame protected paired amp unmute readback PASS',b'Flame OEM instance-volume absent acdb=',b'Flame CVD matched wire hdr=',b'Flame: physical USB session provider bound',b'Flame Native CORE V3 Ready\0',b'Flame normal clean standby new generation=')
 for m in required:check(m in image,'missing implementation marker '+repr(m))
 marks=('flame_audio_owner_rx_acdb_locked','flame_audio_owner_safe_volume_policy_locked','flame_audio_owner_media_rx_acdb_locked','flame_audio_owner_pcm_ack_locked','cs35l36_flame_dapm_gate_media_locked','flame_machine_media_gate_commit_locked')
 syms={l.split()[2]:l.split()[1] for l in (v.out/'System.map').read_text().splitlines() if len(l.split())>=3}
 for s in marks:check(syms.get(s) in ('T','t'),'final linked implementation absent: '+s)
 abi=g.abi(v.out,rd)
 g.qemu_evidence(v.qemu_log,g.sha(image),g.sha(rd))
 seen=set()
 for ln in v.source_manifest.read_text('ascii').splitlines():
  m=re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9_.+,/-]+)',ln);check(m is not None,'bad source manifest')
  dig,name=m.groups();f=Path(name);check(not f.is_absolute() and '..' not in f.parts and name not in seen,'unsafe source path')
  check(g.file_sha(v.src/f)==dig,'source mismatch: '+name);seen.add(name)
 check({'sound/soc/codecs/cs35l36.c','sound/soc/qcom/qdsp6/flame-adm-volume-proof.h','sound/soc/qcom/flame-machine-binder.c','drivers/usb/dwc3/dwc3-qcom-legacy.c'}<=seen and len(seen)>=106,'source manifest incomplete')
 ko=(v.out/'modules.order').read_text().splitlines(); check(len(ko)>0 and len(set(ko))==len(ko),'bad modules.order')
 for name in ko:
  f=Path(name);check(f.suffix=='.o' and not f.is_absolute() and '..' not in f.parts,'unexpected module path'); p=v.out/f.with_suffix('.ko');check(p.is_file() and p.stat().st_size>0,'compiled module missing '+str(p))
 comp=gzip.compress(image,compresslevel=6,mtime=0)
 struct.pack_into('<I',h,8,len(comp));h[576:608]=g.boot_id(comp,rd,b'',b'',dt)
 new=bytes(h)+g.pad(comp)+g.pad(rd)+g.pad(dt);_,nk,nr,nd=g.split_boot(new)
 check(gzip.decompress(nk)==image and nr==rd and nd==dt,'final boot image payload mismatch')
 check(not v.kit.exists(),'output kit exists');v.kit.mkdir(parents=True)
 for name in ('1-loader.img','Probe.ps1'): (v.kit/name).write_bytes(g.kit_read(v.r20_kit,name))
 (v.kit/'2-ram.img').write_bytes(new)
 part={name:g.file_sha(v.kit/name) for name in ('1-loader.img','2-ram.img')}
 (v.kit/'SHA256SUMS').write_text(''.join(d+'  '+n+'\n' for n,d in part.items()),encoding='ascii')
 check(g.manifest(v.kit)==part,'final kit SHA256SUMS mismatch')
 report={'sources':len(seen),'compiled_modules':len(ko),'config':g.sha(kconfig),'Image':g.sha(image),'Image.lz4':g.file_sha(v.out/'arch/arm64/boot/Image.lz4'),'DTB':g.sha(dt),'ramdisk':g.sha(rd),**part,**abi,'QEMU':'PID1/Android init fixture only','phone_audio':'unverified'}
 print(json.dumps(report,indent=2))
if __name__=='__main__':main()
