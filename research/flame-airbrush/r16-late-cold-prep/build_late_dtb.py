#!/usr/bin/env python3
"""Deterministically transform exact R15 experiment DT into disabled-template late owner.
No live FDT import, no RAM repack, no hardware access.
"""
import argparse,hashlib,json,struct,shutil,subprocess,sys
from pathlib import Path
P=Path(__file__).resolve().parent
import fdt_parse as base
p=argparse.ArgumentParser();p.add_argument('reference',type=Path);p.add_argument('candidate',type=Path)
p.add_argument('--fdtput',default='fdtput');a=p.parse_args()
raw=a.reference.read_bytes();assert hashlib.sha256(raw).hexdigest()=='88186790e9478560bec8645972bea51de2b3b7a6e6ef46a6425c5c522040dcdd'
se=base.BUS;id=se+'/s2mpg01-id@66';t=base.parse_fdt(raw);tl=struct.unpack('>I',t[base.TLMM]['phandle'])[0];pm=struct.unpack('>I',t[base.PM]['phandle'])[0]
assert t[se]['google,flame-abc-pio-only']==b'' and t[id]['status']==b'okay\0'
assert set(t[id])=={'compatible','status','reg','pon-gpios','ready-gpios','perst-gpios'}
assert t[id]['compatible']==b'google,flame-s2mpg01-cold-id\0'
assert struct.unpack('>III',t[id]['pon-gpios'])==(tl,29,0)
assert struct.unpack('>III',t[id]['ready-gpios'])==(pm,11,0)
assert struct.unpack('>III',t[id]['perst-gpios'])==(pm,2,1)
assert not any(k.startswith(id+'/') for k in t)
for n in (base.PCIE,base.PHY,base.PROFILE,'/soc@0/video-codec@aa00000'):
 assert t[n]['status']==b'disabled\0'
assert 'google,abc-manual-id' not in t[base.PCIE]
# Prove known conflicting same-MMIO SPI and alternate PON/INTB functions unavailable.
for n in (se.replace('/i2c@','/spi@'),se.rsplit('/',1)[0]+'/spi@c94000','/soc@0/geniqup@ac0000/spi@a84000','/soc@0/geniqup@ac0000/serial@a84000'):
 assert t[n]['status']==b'disabled\0'
# Exact four differences; no early pinctrl action or extra DT dependency.
want={k:dict(v) for k,v in t.items()}
del want[se]['google,flame-abc-pio-only']
want[se]['google,flame-abc-late-id']=b''
want[id]['status']=b'disabled\0'
want[id]['intb-gpios']=struct.pack('>III',tl,41,0)
assert not a.candidate.exists()
shutil.copyfile(a.reference,a.candidate)
f=lambda *args:subprocess.run([a.fdtput,*args],check=True)
c=str(a.candidate)
f('-d',c,se,'google,flame-abc-pio-only')
f(c,se,'google,flame-abc-late-id')
f('-ts',c,id,'status','disabled')
f('-tx',c,id,'intb-gpios',format(tl,'x'),'29','0')
made=a.candidate.read_bytes()
assert base.parse_fdt(made)==want
print(json.dumps({'reference_sha256':hashlib.sha256(raw).hexdigest(),'candidate_sha256':hashlib.sha256(made).hexdigest(),'candidate_properties_changed_only':[se+'/google,flame-abc-pio-only removed',se+'/google,flame-abc-late-id added',id+'/status disabled',id+'/intb-gpios TLMM41 added'],'same_all_other_nodes_and_properties':True,'no_active_client_at_boot':True,'venus_still_disabled_late_gate_usable':True},indent=2,sort_keys=True))
