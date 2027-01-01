#!/usr/bin/env python3
"""Prepare the eight matching RAM modules plus late manual Venus gate from exact project/ACK/FTS sources. Builds never load modules or touch a phone."""
import argparse,hashlib,shutil,subprocess,sys,tarfile
from pathlib import Path
def req(v,m):
    if not v:raise ValueError(m)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
ACK_PINS={'drivers/i2c/busses/i2c-qcom-geni.c': '41e6b18e1084d3a11a27928ec4d15f099a6f7f0a313bf6d2e5fada7437ddfce8', 'drivers/power/supply/max1720x_battery.c': 'e9cda6e989c58dd5fc8baf0fe94a8635092ef176dc8922fd9d39487a63b5fc53', 'drivers/input/misc/pm8941-pwrkey.c': '2b28b7605514436427c7fbb72a57e271a2e3673ea2c9e73f26576df6b64f9029', 'drivers/rtc/rtc-pm8xxx.c': 'a7364852aae55844e117d7799bd1be339775ae576af6d131269da6d5500826d6', 'drivers/thermal/thermal_hwmon.h': 'c992845de5a485422d1a3efe4e60051dd0b20588d203875dce3f9fe5f303313c', 'drivers/usb/gadget/function/f_acm.c': 'af4cc45460315e7f35b5f9a5914b3a17b9d021726c103447d29a6eb787bbf02e', 'drivers/thermal/qcom/tsens.c': '3c50145ee28403cb45dd00e86b4d72a6b11e1d82a84c993ea7b99e722fff98a8', 'drivers/thermal/qcom/tsens.h': 'e38079acda04977b505a75886710e50144112c72d36945492f8d863a3d2eb6c9', 'drivers/thermal/qcom/tsens-v2.c': 'be50a5ca1b1ec6d4dfd20bed2e41e4b5d3abc04394655e56500afb5e36285b56', 'drivers/thermal/qcom/tsens-v1.c': '49a077f16fdb9e004a99bf4419ec17c7341dd4b838cbbe3fd8ac5e427ee87db0', 'drivers/thermal/qcom/tsens-v0_1.c': '599525421e59a2aca160c8d9788d8ac3fbfdad770f9741cb4d59b312b0dee1d7', 'drivers/thermal/qcom/tsens-8960.c': 'd763626d2479dfb88e1ec4fee809dda034264c072b2d1910068dd3d419305fc9'}
def build(k,extra,ft,out):
    req(not out.exists() and not out.is_symlink() and out.parent.is_dir(),'fresh private destination required')
    req(sha(ft)=='646a48855cae9ff6c4e643e308ddc277f929a5f2e7a38b7b2211962114c033ab','wrong reference FTS source')
    wanted={'i2c-qcom-geni.c':'drivers/i2c/busses/i2c-qcom-geni.c','max1720x_battery.c':'drivers/power/supply/max1720x_battery.c','pm8941-pwrkey.c':'drivers/input/misc/pm8941-pwrkey.c','rtc-pm8xxx.c':'drivers/rtc/rtc-pm8xxx.c','thermal/thermal_hwmon.h':'drivers/thermal/thermal_hwmon.h'}
    wanted.update({'thermal/qcom/'+n:'drivers/thermal/qcom/'+n for n in ('tsens.c','tsens.h','tsens-v2.c','tsens-v1.c','tsens-v0_1.c','tsens-8960.c')})
    # Two source roots are also supported for the partially lazy-materialized *same pinned* ACK checkout:
    # pick the first tree, the authoritative F25/6.18.39 patched copy.
    def src(n):
        files=[(r/n) for r in k if (r/n).is_file()]
        req(files and sha(files[0])==ACK_PINS[n],'missing or wrong matched ACK source '+n)
        return files[0]
    for n in wanted.values():src(n)
    a=src('drivers/usb/gadget/function/f_acm.c')
    out.mkdir(mode=0o700);ext=out/'ext';ext.mkdir()
    for n,s in wanted.items():
        dst=ext/n;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src(s),dst)
    diag=out/'research/flame-diagnostic';diag.mkdir(parents=True)
    for n,pin in PINS.items():
        source=extra/n;req(sha(source)==pin,'wrong reviewed source '+n)
        if n=='boot_watch.c':dst=ext/n
        elif n.startswith('late/'):dst=out/n
        else:dst=diag/n.split('/')[-1]
        dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,dst)
    pos=out/'phone-src/drivers/usb/gadget/function/f_acm.c';pos.parent.mkdir(parents=True);shutil.copyfile(a,pos)
    subprocess.run([sys.executable,'-B','research/flame-diagnostic/cdc.py'],cwd=out,check=True)
    req((ext/'flamelog.c').is_file(),'console not generated')
    fts=ext/'fts';fts.mkdir()
    with tarfile.open(ft) as tf:
        for member in tf.getmembers():
            if not member.isfile():continue
            parts=Path(member.name).parts;req(parts[1:5]==('drivers','input','touchscreen','fts_touch') and all(s not in ('.','..','') for s in parts),'unsafe archive member')
            dest=fts.joinpath(*parts[5:]);dest.parent.mkdir(parents=True,exist_ok=True)
            with tf.extractfile(member) as rd,dest.open('xb') as wr:shutil.copyfileobj(rd,wr)
    def body(p,s,b):
        t=p.read_text();req(t.count(s)==1,'unexpected FTS anchor '+s)
        i=t.index('{',t.index(s));j=t.index('\n}',i);p.write_text(t[:i]+'{\n'+b+t[j:])
    body(fts/'fts.c','static int fts_fw_update(struct fts_ts_info *info)\n{','    return fts_init_sensing(info);')
    for fn in ('flashProcedure','flash_burn'):body(fts/'fts_lib/ftsFlash.c','int '+fn+'(', '    return -EPERM;')
    mk=fts/'Makefile';m=mk.read_text();a='obj-$(CONFIG_TOUCHSCREEN_STM_FTS_DOWNSTREAM)';req(m.count(a)==1,'FTS Kbuild anchor');mk.write_text(m.replace(a,'obj-m')+'\nccflags-y += -DCONFIG_TOUCHSCREEN_STM_FTS_DOWNSTREAM_SPI=1 -Wno-error\n')
    (ext/'Makefile').write_text('ccflags-y += -I$(srctree)/drivers/usb/gadget/function\nobj-m := flamelog.o boot_watch.o fts/ pm8941-pwrkey.o rtc-pm8xxx.o i2c-qcom-geni.o max1720x_battery.o qcom_tsens.o\nqcom_tsens-y := thermal/qcom/tsens.o thermal/qcom/tsens-v2.o thermal/qcom/tsens-v1.o thermal/qcom/tsens-v0_1.o thermal/qcom/tsens-8960.o\n')
    for p in sorted(out.rglob('*')):
        if p.is_file():print(sha(p),p.relative_to(out))
PINS={'boot_watch.c': '6e864aeb642f3bda75f80cdb6e9578d7c2ccb5245f2ccb0af5ff47cee303f8be', 'late/Makefile': 'bfe751f626feb593e4711a4101d5ec6ed04c56c21a7e2addd1e34be3b4a5e706', 'late/flame_venus_gate.c': 'b2bb0811a0522332ad57a440635b2ae7e837ff30ebd100e26862a3d41e556917', 'research/flame-diagnostic/bootmarks.h': 'f0385f867a803a2279550ed2da89df9beb6270c21eeebd07432165f313705f4d', 'research/flame-diagnostic/cdc.py': '5d4293f5ce908c2895270b3e6ab248bcc97a28c0a941a08a4b46a8d75c650496', 'research/flame-diagnostic/log_filter.h': '7d465abfd61c03ce421ab7db968e942e39d87e03ecc81a23468a928d2d1f09ca', 'research/flame-diagnostic/security_events.h': 'ce0fb567062d18099a7b5771a14f5258f684e9856955db5692241f3692371481', 'research/flame-diagnostic/stream.h': '16d80aa6d5d818b4d5cb2fc3c740546a1cb6790f5f22d9d987b046e3c1f2ab98', 'research/flame-diagnostic/display_trace.py': '82b3bda873229ee380be6b99761ef46e4bbc5fca7d7c1a7767e92fbb85ca52e9'}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--ack',type=Path,action='append',required=True);a.add_argument('reviewed',type=Path);a.add_argument('fts',type=Path);a.add_argument('out',type=Path)
    v=a.parse_args();build(v.ack,v.reviewed,v.fts,v.out)
