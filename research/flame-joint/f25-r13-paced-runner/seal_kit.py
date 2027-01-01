#!/usr/bin/env python3
"""Offline seal of the one-piece R13 test kit, contingent on real R13 Kbuild, ABI, images, two-inode vendor and private probe.
No ADB, no fastboot, no remote upload; never archives a directory recursively."""
import argparse,hashlib,json,os,subprocess,sys,tempfile,zipfile
from pathlib import Path
from types import SimpleNamespace
import assemble_joint as V
import render_host as H
import repack_joint as B
import stage_test as T
from verify_stream import RCP,FWD,REV,R13
HERE=Path(__file__).resolve().parent
SETUP='35258f0a081c2c34ef2ec9d184ee0b1b3a84e0d5294ca26ffccc1233dd885c0e'
AIR={'Check-Airbrush-AfterBoot.cmd':'ef927d56906c4864d7bbd538289374829b6f16a99aae62fb5462e90f37b0a483','Check-Airbrush-AfterBoot.py':'5ceb558053e7ba664b5b76da95b0cd30a28caa114ea641b302960e82fdd2e44e'}
ZIPPREFIX='Flame-R13/'
def req(v,m):H.req(v,m)
def guarded(src,pin):
    req(src.is_file() and not src.is_symlink() and H.sha(src)==pin,'missing, changed or unsafe file: '+src.name);return src.read_bytes()
def seal(a):
    req(a.dest.parent.is_dir() and a.dest.suffix=='.zip' and not a.dest.exists() and not a.dest.is_symlink(),'new single zip only')
    bdir=a.stage/'kit';boot=H.frozen(bdir/'REPACK-VERIFICATION.json',a.boot_sha);abi=H.frozen(a.stage/'evidence/r13-module-abi.json',a.abi_sha)
    req(boot['lock']['all_module_abi_receipt_sha256']==a.abi_sha and boot['lock']['vmlinux_sha256']==abi['vmlinux_sha256']==H.sha(a.kbuild/'vmlinux'),'unreviewed, mismatched ELF/ABI')
    parser=B.load_parser(a.stock_repack);base=B.openbase(a.r11_zip,parser);inp=B.make_inputs(parser,base,a.kbuild,a.early,a.stage/'direct.candidate.dtb',a.stage/'evidence/r13-module-abi.json',a.abi_sha)
    parser.validate_lock(boot['lock'],inp)
    exact_loader=guarded(bdir/'1-loader.img',H.LOADER);exact_ram=guarded(bdir/'2-ram.img',boot['ram_sha256'])
    fresh=parser.verify_pair(base,inp,exact_ram,exact_loader)
    req(fresh==boot and b'qcom_camss.flame_csid_frame_sync' not in base.header and b'flame_csid_frame_sync' in inp.image,'kernel repack or sync mode cannot be verified')
    members={}
    def add(n,b):
        req(n and n not in members and n[0]!='/' and all(c not in ('','..','.') for c in n.split('/')) and '\\' not in n,'duplicate/unsafe archive member');members[n]=b
    with tempfile.TemporaryDirectory(dir=a.dest.parent) as temp:
        w=Path(temp);host=w/'host';test=w/'tests';H.build(a.r11_zip,a.stage,a.vendor,host,(RCP,a.boot_sha,a.abi_sha))
        rs=H.sha(host/'release-lock.json');cs=H.sha(host/'Common.ps1')
        T.build(SimpleNamespace(repo=a.repo,orig=a.r11_zip,host=host,kernel=a.stage,vendor=a.vendor,c2=a.c2,apk=a.apk,out=test,sync='N',release_sha=rs,common_sha=cs,abi_sha=a.abi_sha,vendor_sha=RCP))
        release=json.loads((host/'release-lock.json').read_bytes());lock=json.loads((test/'candidate-lock.json').read_bytes())
        req(release['vendor']['sha256']==R13 and release['kit']['2-ram.img']['sha256']==boot['ram_sha256'],'release lock unpaired')
        # Whitelist: never include user log dirs, raw vendor images, keys, or arbitrary compiled outputs.
        for n in ('01-Flash-R13.cmd','02-Boot-R13.cmd','Restore-R11.cmd','Common.ps1','Flash.ps1','Boot.ps1','release-lock.json'):add(n,(host/n).read_bytes())
        req('r11-to-r13.delta.bin' in members['Common.ps1'].decode() and FWD in members['Common.ps1'].decode(),'host delta naming/lock mismatch')
        for n,s in lock['files'].items():add(n,guarded(test/n,s))
        for n in ('candidate-lock.json','Test-R13-Venus.ps1'):add(n,(test/n).read_bytes())
        add('kit/1-loader.img',exact_loader);add('kit/2-ram.img',exact_ram);add('direct.candidate.dtb',guarded(a.stage/'direct.candidate.dtb',B.DT))
        add('kit/REPACK-VERIFICATION.json',guarded(bdir/'REPACK-VERIFICATION.json',a.boot_sha));add('evidence/r13-module-abi.json',guarded(a.stage/'evidence/r13-module-abi.json',a.abi_sha));add('evidence/r13-vendor-audit.json',guarded(a.vendor/'receipt.json',RCP))
        add('r11-to-r13.delta.bin',guarded(a.vendor/'forward.delta.bin',FWD));add('r13-to-r11.delta.bin',guarded(a.vendor/'inverse.delta.bin',REV))
        for n,s in AIR.items():add(n,guarded(a.airbrush/n,s))
        # Optional exact binding, but no physical write mode exists in this CLI. A bad pairing is a build blocker.
        pp=subprocess.run([sys.executable,'-B',str(a.airbrush/'Check-Airbrush-AfterBoot.py'),'--make-id-pin',str(a.kbuild/'vmlinux'),str(a.kbuild/'arch/arm64/boot/Image.gz'),str(a.stage/'direct.candidate.dtb'),H.KERNEL],capture_output=True,timeout=90,check=True)
        al=json.loads(pp.stdout);req(set(al)=={'airbrush_probe'} and al['airbrush_probe']['scope']=='airbrush-observation-v4' and al['airbrush_probe']['kernel_release']==H.KERNEL,'wrong status-only pin');add('airbrush-lock.json',pp.stdout)
        add('Camera/Setup-R13-YuvProbe.ps1',guarded(HERE/'Setup-R13-YuvProbe.ps1',SETUP))
        add('README-QUICK.zh-CN.txt',(HERE/'kit_template.zh-CN.txt').read_bytes())
        add('SHA256SUMS',''.join(f'{H.h(b)}  {n}\n' for n,b in sorted(members.items())).encode('utf-8'))
        dest=w/'kit.zip'
        with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=8) as z:
            for n,b in sorted(members.items()):
                zi=zipfile.ZipInfo(ZIPPREFIX+n,date_time=(2027,1,1,0,0,0));zi.external_attr=0o600<<16;z.writestr(zi,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=8)
        with zipfile.ZipFile(dest) as z:
            req(z.testzip() is None and sorted(z.namelist())==[ZIPPREFIX+n for n in sorted(members)],'final ZIP member mismatch')
            for n,b in members.items():req(H.h(z.read(ZIPPREFIX+n))==H.h(b),'ZIP readback mismatch: '+n)
        os.link(dest,a.dest)
    return {'zip_sha256':H.sha(a.dest),'zip_bytes':a.dest.stat().st_size,'members':len(members),'vendor':R13,'release':H.KERNEL,'pair_untested_on_phone':True}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);[p.add_argument(n,type=Path) for n in ('r11_zip','stage','vendor','kbuild','early','stock_repack','repo','c2','apk','airbrush','dest')];p.add_argument('--boot-sha',required=True);p.add_argument('--abi-sha',required=True);a=p.parse_args();print(json.dumps(seal(a),indent=2))
