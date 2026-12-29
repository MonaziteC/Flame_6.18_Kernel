#!/usr/bin/env python3
"""Offline exact vendor policy migration. Preserve all non-speaker routes.
Usage: prepare-policy.py ORIGINAL_VENDOR_ETC NEW_OUTPUT_DIRECTORY
No device operations, no in-place modifications, no stock property changes.
"""
import argparse, hashlib, json
from pathlib import Path
import xml.etree.ElementTree as ET
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
a=parser.parse_args();src=a.source.resolve();dst=a.output.resolve()
assert src != dst and not dst.exists(), 'use an independent output directory'
name='audio_policy_configuration'
variants=[('',15299,'e15fb1fb3714721c7e568f48bec6ddace27f4681cab598ff17607f76eda7bb2c',15167,'1e2886a1bcffa8d481fbd74e29acd31aff665a8818307e79e388ca423163b4e1'),('_a2dp_offload_disabled',12620,'f993059d07f052ecb0cd2ef05bf248820ad3477a9f6fbf0f89c221cdaeec32fd',12502,'fbf2c9b9f6008f423d684b7d9476d6b81da00850394549bce0bbd76d527679dd'),('_bluetooth_legacy_hal',12615,'eaa1523e43056430266d7ccb730eed1717137a6de9d38471fbc454c5ce48ff2c',12497,'10745dfb6d60b78aed71b953ef02dba9262612dac9dd668e3d538e216e4f8933')]
records={}
for i,(suffix,size,sha,new_size,new_sha) in enumerate(variants):
    f=name+suffix+'.xml';p=src/f;assert p.is_file() and not p.is_symlink()
    b=p.read_bytes();assert (len(b),hashlib.sha256(b).hexdigest())==(size,sha),(f,'unexpected original')
    orig=b'sources="primary output,raw,deep_buffer,compressed_offload,mmap_no_irq_out,voip_rx'+(b'' if i else b',haptic')+b'"'
    assert b.count(orig)==2
    new=b.replace(orig,b'sources="primary output"')
    assert (len(new),hashlib.sha256(new).hexdigest())==(new_size,new_sha)
    oldtree=ET.fromstring(b);newtree=ET.fromstring(new);modpath='./modules/module[@name="primary"]';newprimary=newtree.find(modpath);oldprimary=oldtree.find(modpath)
    for sink in ('Speaker','Speaker Safe'):
        node=newprimary.find('./routes/route[@sink="'+sink+'"]');assert node.get('sources')=='primary output';node.set('sources',oldprimary.find('./routes/route[@sink="'+sink+'"]').get('sources'))
    assert ET.tostring(oldtree)==ET.tostring(newtree),(f,'unrelated XML changed')
    records[f]=(new,{'old_size':size,'old_sha256':sha,'size':new_size,'sha256':new_sha})
dst.mkdir(parents=True,exist_ok=False)
for f,(b,record) in records.items(): (dst/f).write_bytes(b)
(dst/'POLICY-MANIFEST.json').write_text(json.dumps({f:r for f,(_,r) in records.items()},indent=2)+'\n')
print('All three exact policy migrations and whole-XML non-target equality verified.')
