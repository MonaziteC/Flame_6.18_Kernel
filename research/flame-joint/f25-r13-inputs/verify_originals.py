#!/usr/bin/env python3
"""Verify the owner's eight original release ZIPs and prove transport generation against actual R10->R11 bytes."""
import argparse,hashlib,io,json,re,tempfile,zipfile
from pathlib import Path
from block_delta import BLOCK,emit,records,req
from recover_inputs import R11,SIZE

ZIPS={
 "Flame-F25-R4-GCam-SSC.zip":"ffa400f1a01729896ba06ab2a9b8ee50d3be60f8cb97aca12041dc97dea57a71",
 "Flame-F25-R5-Delta.zip":"57581e2e501446b5a2f9a308a6e74bc70231f97006978ec4c80a93e93b5b80c9",
 "Flame-F25-R7-Delta.zip":"b66f0079524b84b614fd7b4ec3893aa3c74654103c005acded0bcf16142db7d8",
 "Flame-F25-R8-Hotfix.zip":"1fd18326cd04a329d310983d5af52738670e84f67cd3d08a5392b35d319221ea",
 "Flame-F25-R9-Joint-Diagnostic.zip":"ced3e678e44f5a022f6ea5e14a9c43b2d7b716efa97c91fd63e0765d38520eb5",
 "Flame-F25-R10-Joint-Diagnostic.zip":"a5c87abdf7bcfec85511889c1eb9d834d9208d474005cbfa349bb36d87fadec3",
 "Flame-F25-R11-Joint-Codec2-Proof.zip":"01e4e82434389d19235cbe162c92140601ce67fed77f4546b145944bcbf4b782",
 "Flame-R23-F25-Reproducible-Baseline.zip":"c3a6f4a17d5f120d0d4b9e50b81674eb46df2b2967082c86e83ffd0d78ce89be",
}
def sha(b): return hashlib.sha256(b).hexdigest()
def check_archives(folder):
    for name,want in ZIPS.items():
        with (folder/name).open('rb') as f:
            req(hashlib.file_digest(f,'sha256').hexdigest()==want,f'wrong original: {name}')
    with zipfile.ZipFile(folder/list(ZIPS)[6]) as z:
        seen={}; prefix="Flame-R11/"
        for line in z.read(prefix+"SHA256SUMS").decode().splitlines():
            h,rel=line.split("  ",1)
            req(rel not in seen and re.fullmatch(r'[0-9a-f]{64}',h) and sha(z.read(prefix+rel))==h,'R11 member hash or duplicate')
            seen[rel]=h
        members=z.namelist()
        req(len(members)==37 and set(members)=={prefix+p for p in [*seen,'SHA256SUMS']},'bad R11 member set')
        c=json.loads(z.read(prefix+'candidate-lock.json')); release=json.loads(z.read(prefix+'release-lock.json'))
        req(release['kernel_release']==c['kernel_release'] and release['vendor']=={'bytes':SIZE,'sha256':R11},'release mismatch')
        req(all(seen.get(p)==h for p,h in c['files'].items()),'wrong candidate file')
        abi=json.loads(z.read(prefix+'evidence/r11-module-abi.json'))
        req(abi['release']==release['kernel_release'] and abi['module_count']==108 and abi['all_crc_records']==5829,'wrong kernel ABI receipt')
        return {'archives':len(ZIPS),'kit_members':len(members),'r11_abi_receipt_modules':abi['module_count'],'r11_abi_receipt_crcs':abi['all_crc_records'],'kernel_release':abi['release']}
class Overlay:
    def __init__(self,s,delta):self.src=s;self.delta=delta
    def seek(self,off): return self.src.seek(off)
    def read(self,n):
        pos=self.src.tell(); data=self.src.read(n)
        if len(data)==BLOCK:return self.delta.get(pos,data)
        return data

def check_transport(folder,raw):
    changes={}
    for name,member in zip(list(ZIPS)[1:6],['delta.bin','delta.bin','delta.bin','Flame-R9/r8-to-r9.delta.bin','Flame-R10/r9-to-r10.delta.bin']):
        with zipfile.ZipFile(folder/name) as z,z.open(member) as d:
            changes.update(records(d,SIZE))
    with zipfile.ZipFile(folder/list(ZIPS)[6]) as z:
        orig=z.read('Flame-R11/r10-to-r11.delta.bin')
        release=json.loads(z.read('Flame-R11/release-lock.json'))['sources']['R10']
    req(sha(orig)==release['delta_sha256'],'invalid R11 direct source delta')
    with zipfile.ZipFile(folder/list(ZIPS)[0]) as z,z.open('vendor_Flame_R23-F25-Camera-SSC-R4.img') as base,raw.open('rb') as new,tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp);result=emit(Overlay(base,changes),new,SIZE,release['sha256'],R11,work)
        req((work/'forward.delta.bin').read_bytes()==orig and result['changed_blocks']==release['records'],'R11 direct delta not bitwise reproduced')
    return result
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('folder',type=Path);a.add_argument('--prove-transport-with-r11',type=Path)
    v=a.parse_args();r=check_archives(v.folder)
    if v.prove_transport_with_r11:r['transport']=check_transport(v.folder,v.prove_transport_with_r11)
    print(json.dumps(r,indent=2,sort_keys=True))
