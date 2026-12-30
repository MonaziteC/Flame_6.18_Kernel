#!/usr/bin/env python3
"""Read-only comparison of already-existing host audit policy binaries.
No policy compilation, loading, or release generation.
Arguments: existing query helper, baseline binary, narrow prior audit binary,
followed by exact input CIL declaration files.
"""
import re, subprocess, sys
from pathlib import Path
query,baseline,strict,*files=sys.argv[1:]
names=set()
for path in files:
    for m in re.finditer(r'^\(typeattributeset appdomain \(([^()]+)\)\)',Path(path).read_text(),re.M):
        names.update(m.group(1).split())
domains=sorted(names|{'surfaceflinger','bootanim','system_server'})
checks=[(d,'sysfs_gpu','file',v) for d in domains for v in ('ioctl','read','getattr','lock','map','open','watch','watch_reads')]
checks += [(d,'hal_graphics_mapper_service','service_manager','find') for d in domains]
def evaluate(path):
    res=subprocess.run([query,path,'/dev/stdin'],input=''.join(' '.join(x)+'\n' for x in checks),text=True,capture_output=True,check=True)
    entries={}
    for line in res.stdout.splitlines():
        status,*q=line.split()
        if tuple(q) in checks: entries[tuple(q)]=status
    assert len(entries)==len(checks)
    assert set(entries.values())<= {'YES','NO'}
    return entries
a,b=evaluate(baseline),evaluate(strict)
diff=[(k,a[k],b[k]) for k in checks if a[k]!=b[k]]
print('appdomain declarations',len(names),'combined queried domains',len(domains),'permissions',len(checks),'changed',len(diff))
for item in diff:print(item)
assert set((k,aa,bb) for k,aa,bb in diff)==set((k,'YES','NO') for k in checks if k[0]=='isolated_app')
