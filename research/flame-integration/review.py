#!/usr/bin/env python3
"""Local evidence inventory. Never publishes, flashes or approves a build."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import uuid

ARTIFACTS = ('kernel', 'dtb', 'ramdisk', 'system', 'vendor')
CHECKS = ('enforcing', 'qsee_listeners', 'citadel', 'tee_keystore', 'strongbox_keystore',
          'vold_unlock', 'vintf_apex', 'composer_allocator_mapper', 'surfaceflinger',
          'adreno_gles', 'adreno_vulkan', 'prime_fences', 'interactive_home',
          'boot_completed', 'app_switch', 'sleep_wake_unlock', 'no_service_restarts')

def template():
    def entry():
        return {'file':'', 'sha256':''}
    return {'device':'flame', 'revision':'', 'build':'',
            'artifacts':{k:entry() for k in ARTIFACTS},
            'boots':[{'uuid':'', 'build':'', 'checks':{
                k:dict(entry(), result='untested', observation='') for k in CHECKS}} for _ in range(2)]}

def check(path):
    root=path.resolve().parent
    data=json.loads(path.read_text())
    def require(condition, label):
        if not condition:
            raise ValueError(label)
    def verify(item, label):
        f=(root/item['file']).resolve()
        require(f.is_relative_to(root) and f.is_file() and f.stat().st_size>0, label+' file')
        h=hashlib.sha256()
        with f.open('rb') as src:
            for b in iter(lambda:src.read(1048576),b''):
                h.update(b)
        require(h.hexdigest()==item['sha256'],label+' digest')
        return h.hexdigest()
    require(data['device']=='flame' and data['build'].strip(),'device/build')
    require(re.fullmatch('[0-9a-f]{40}',data['revision']),'commit')
    inventory={verify(data['artifacts'][k],k) for k in ARTIFACTS}
    require(len(inventory)==len(ARTIFACTS),'duplicate image')
    seen=set()
    previous=set()
    for boot in data['boots']:
        bid=uuid.UUID(boot['uuid'])
        require(bid.int and bid not in seen and boot['build']==data['build'],'boot identity')
        seen.add(bid)
        current=set()
        for k in CHECKS:
            item=boot['checks'][k]
            require(item['result']=='pass' and item['observation'].strip(),k+' missing or failed')
            digest=verify(item,k)
            require(digest not in previous|inventory,k+' recycled evidence')
            current.add(digest)
        previous.update(current)
    require(len(seen)>=2,'reboot unverified')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path,nargs='?')
    parser.add_argument('--template',action='store_true')
    args=parser.parse_args()
    if args.template:
        print(json.dumps(template(),indent=2))
    elif not args.report:
        parser.error('report required')
    else:
        try:
            check(args.report)
        except (ValueError,TypeError,KeyError,OSError,AttributeError,RuntimeError) as e:
            raise SystemExit('BLOCKED: '+str(e))
        print('Inventory complete. Human review of device evidence required. No release authorized.')
