#!/usr/bin/env python3
"""Local exact F4/F5 vendor data checks against unchanged F4 kernel production C.
Read-only debugfs; buffers stay in memory; never emits OEM payload or device logs.
"""
from pathlib import Path as P
import hashlib,argparse,subprocess as sp,tempfile
p=argparse.ArgumentParser();p.add_argument('kernel',type=P,help='exact replayed/compiled F4 ACK source');p.add_argument('image',type=P,help='authorized local F4 or F5 vendor ext4 image');a=p.parse_args()
def digest(f):
 with f.open('rb') as r:return hashlib.file_digest(r,'sha256').hexdigest()
want={'c89409cee7fa7f6fbf5cf4fce41d762321b7704ff4254d12f1ac4296136e705a','14e62876ebabfe823a8af810e648118b618dfcc75969173e4aeb37eab6885a09'}
if digest(a.image) not in want:raise SystemExit('not exact reviewed F4/F5 vendor image')
header=(a.kernel/'sound/soc/qcom/qdsp6').resolve();here=P(__file__).resolve().parent
prefix='etc/acdbdata/OEM/sm8150-iaxxx-flame-snd-card/'
names=[prefix+n+'_cal.acdb' for n in ['Bluetooth','Codec','General','Global','Handset','Hdmi','Headset','Speaker']]+['etc/acdbdata/adsp_avs_config.acdb']
def load(n):return sp.check_output(['debugfs','-R','cat /'+n,str(a.image)],stderr=sp.DEVNULL)
with tempfile.TemporaryDirectory() as d:
 exe=P(d)/'verify-cases'
 sp.run(['cc','-std=gnu11','-O2','-I'+str(header),str(here/'check-vendor-cases.c'),'-lcrypto','-o',str(exe)],check=True)
 sp.run([str(exe),'profile'],input=load(names[7])+load(names[3]),check=True)
 for i,n in enumerate(names):
  sp.run([str(exe),'volume',str(i)],input=load(n),check=True)
if digest(a.image) not in want:raise SystemExit('original vendor image changed')
print('PASS 4 actual profile/ADM/ASM packing cases and 36 exact database/key volume-absence proofs; no audio hardware invoked')
