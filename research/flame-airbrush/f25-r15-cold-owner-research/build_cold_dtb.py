#!/usr/bin/env python3
"""Exact R13 build-DTB to a cold-ID-only development DTB. Offline only.
Input must match independently pinned R13 reference bytes; no live FDT import.
"""
import argparse, hashlib, json, shutil, struct, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT if (ROOT/'r13_evidence_base.py').exists() else ROOT.parent/'r14-airbrush'))
import r13_evidence_base as base
SE=base.BUS; NODE=SE+'/s2mpg01-id@66'; PCI=base.PCIE
SHA='1a199c2b36a3fea4af358d6ab7a462d26e3fd1b2e87a8141ff32f607899cff66'
def main():
 p=argparse.ArgumentParser();p.add_argument('reference',type=Path);p.add_argument('candidate',type=Path);a=p.parse_args()
 source=a.reference.read_bytes()
 assert hashlib.sha256(source).hexdigest()==SHA
 t=base.parse_fdt(source)
 assert t[PCI]['google,abc-manual-id']==b''
 for n in (PCI,base.PHY,base.PROFILE):assert t[n]['status']==b'disabled\0'
 assert SE in t and NODE not in t and SE+'/s2mpg01@66' not in t
 get=lambda n:struct.unpack('>I',t[n]['phandle'])[0]
 pm=get(base.PM);tl=get(base.TLMM)
 assert base.u32(t[PCI]['ab-pmic-ready-gpios'])==(pm,11,0)
 assert base.u32(t[PCI]['ab-pon-gpios'])==(tl,29,0)
 assert base.u32(t[PCI]['perst-gpios'])==(pm,2,1)
 assert not a.candidate.exists()
 shutil.copyfile(a.reference,a.candidate)
 def f(*args): subprocess.run(['fdtput',*args],check=True)
 c=str(a.candidate)
 f('-d',c,PCI,'google,abc-manual-id')
 f(c,SE,'google,flame-abc-pio-only')
 f('-c',c,NODE)
 f('-ts',c,NODE,'compatible','google,flame-s2mpg01-cold-id')
 f('-ts',c,NODE,'status','okay')
 for k,vals in [('reg',(0x66,)),('pon-gpios',(tl,29,0)),('ready-gpios',(pm,11,0)),('perst-gpios',(pm,2,1))]:
  f('-tx',c,NODE,k,*[format(x,'x') for x in vals])
 # Byte-for-byte properties within every preexisting board node: exact two
 # modifications only, no changes to audio/camera/SSC/Venus/boot/pci host.
 expected=base.parse_fdt(source)
 del expected[PCI]['google,abc-manual-id']
 expected[SE]['google,flame-abc-pio-only']=b''
 expected[NODE]={'compatible':b'google,flame-s2mpg01-cold-id\0','status':b'okay\0'}
 for k,vals in [('reg',(0x66,)),('pon-gpios',(tl,29,0)),('ready-gpios',(pm,11,0)),('perst-gpios',(pm,2,1))]:
  expected[NODE][k]=struct.pack('>'+str(len(vals))+'I',*vals)
 got=base.parse_fdt(a.candidate.read_bytes())
 assert got==expected, 'unexpected extra DT change'
 print(json.dumps({'variant_sha256':base.sha(a.candidate.read_bytes()),'only_removed':PCI+'/google,abc-manual-id','only_added':[SE+'/google,flame-abc-pio-only',NODE]},indent=2))
if __name__=='__main__':main()
