#!/usr/bin/env python3
"""Verify BOTH directions of the actual R11->R13 block delta without retaining raw vendor images."""
import argparse,contextlib,hashlib,json,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'f25-r13-inputs'))
from block_delta import BLOCK,records,req
from recover_inputs import R11,SIZE
from verify_originals import ZIPS,check_archives
from joint_pins import ELF,CAMERA,KERNEL,PROOF
R13='f55df31c6665fc2de09c98ae799256a593fa5ed101ea2b7425efb8422d4165a4'
RCP='9ff4159dc1e39b6fec306b2e1f1abd40e6f45964c60859376d07c7cd48047414'
FWD='a8c0783f60f59a803d567a0d10dd76e4440eeb3a962103ce2c0057e12baaa896'
REV='936a3c32657c4d6f320d8d50395ccc04b5b2cd2c8a46502c4328463148dfb42f'
HOPS=['delta.bin','delta.bin','delta.bin','Flame-R9/r8-to-r9.delta.bin','Flame-R10/r9-to-r10.delta.bin','Flame-R11/r10-to-r11.delta.bin']
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(folder,d):
    req(sha(d/'receipt.json')==RCP,'wrong verified actual vendor receipt');r=json.loads((d/'receipt.json').read_bytes())
    req(r['base_sha256']==R11 and r['target_sha256']==R13 and r['bytes']==SIZE and r['modified_payloads']=={'/bin/flame_c2_probe':ELF,'/lib64/libcamera.so':CAMERA} and r['kernel_release_required']==KERNEL and r['native_receipt_path']==PROOF,'wrong pair')
    req(r['forward.delta.bin']['sha256']==sha(d/'forward.delta.bin')==FWD and r['inverse.delta.bin']['sha256']==sha(d/'inverse.delta.bin')==REV,'wrong delta digest')
    with contextlib.ExitStack() as st:
        archives=list(ZIPS)[:7];q=[st.enter_context(zipfile.ZipFile(folder/n)) for n in archives]
        # Verify exact archive SHA without a full raw copy. Readers are kept open; decompressed
        # bytes are streamed independently and pinned to exact R11/R13 hashes as well.
        for n,s in zip(archives,q):req(sha(folder/n)==ZIPS[n],'wrong inherited archive '+n)
        raw=st.enter_context(q[0].open('vendor_Flame_R23-F25-Camera-SSC-R4.img'))
        streams=[iter(records(st.enter_context(z.open(n)),SIZE)) for z,n in zip(q[1:],HOPS)]
        streams.extend(iter(records(st.enter_context((d/n).open('rb')),SIZE)) for n in ('forward.delta.bin','inverse.delta.bin'))
        cur=[next(it,None) for it in streams];hashes=[hashlib.sha256() for _ in range(3)];changed=0
        for off in range(0,SIZE,BLOCK):
            b=raw.read(BLOCK);req(len(b)==BLOCK,'source input truncated')
            for i,(it,row) in enumerate(zip(streams,cur)):
                if i==6:
                    before=b;hashes[0].update(b)
                    req((row is not None and row[0]==off)==(cur[7] is not None and cur[7][0]==off),'asymmetric offsets')
                    if row is not None and row[0]==off:req(before!=row[1],'redundant forward record');changed+=1
                if i==7:hashes[1].update(b)
                if row is not None and row[0]==off:b=row[1];cur[i]=next(it,None)
            req(b==before,'inverse not byte-exact');hashes[2].update(b)
        req(not raw.read(1) and all(row is None for row in cur),'trailing source/deltas')
        actual=[x.hexdigest() for x in hashes];req(actual==[R11,R13,R11] and changed==r['changed_blocks']==590,'end-to-end SHA or block count mismatch')
    return {'archive_count':7,'composed_images':actual,'bytes_per_image':SIZE,'changed_blocks':changed,'private_runtime_verified':False}
if __name__=='__main__':
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('archives',type=Path);a.add_argument('vendor',type=Path);v=a.parse_args();print(json.dumps(verify(v.archives,v.vendor),indent=2))
