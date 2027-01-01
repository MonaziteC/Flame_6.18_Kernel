#!/usr/bin/env python3
"""Render PRIVATE R15 host scripts from public-safe templates and independently reviewed local locks.
No device I/O, no source edits, no upload. Unrendered templates are not a runnable test kit.
"""
import argparse, hashlib, json, re, os
from pathlib import Path

HOST_FILES=(
    'Common.ps1','Flash.ps1','Boot.ps1','01-Flash-R15.cmd','02-Boot-R15.cmd','Restore-R13.cmd',
    'R15Awake/SensorGuard.ps1','R15Awake/SensorIntegration.ps1','R15Awake/PublicProof.ps1',
    'Test-R15-Camera.ps1','Test-R15-Joint.ps1','Test-R15-Joint-ForceAwake.ps1',
)
CANDIDATE_FILES=(
    'modules/flame_venus_gate.ko','modules/venus-core.ko','modules/venus-dec.ko',
    'Venus/venus-firmware.sha256','R15Awake/SensorGuard.ps1','R15Awake/SensorIntegration.ps1',
    'R15Awake/PublicProof.ps1','Public/FlamePublicAvcProof.apk','Check-R15-Airbrush.py',
    'r13_evidence_base.py','r15-airbrush-reference.dtb','Test-R15-Camera.ps1','Camera/FlameYuvProof.apk',
)
HEX=re.compile(r'^[a-f0-9]{64}$')
PIN=re.compile(rb'__PIN_([A-Z0-9_]+)__')
UNRESOLVED=re.compile(rb'__(?:PIN_[A-Z0-9_]+|RELEASE_LOCK_SHA|COMMON_SHA|CANDIDATE_SHA|RUNNER_SHA)__')

def need(ok,why):
    if not ok: raise ValueError(why)

def H(b):return hashlib.sha256(b).hexdigest()

def strict_json(b):
    def hook(pairs):
        d={}
        for k,v in pairs:need(k not in d,'duplicate JSON field');d[k]=v
        return d
    return json.loads(b,object_pairs_hook=hook)

def regular(p):
    need(p.is_file() and not p.is_symlink(),'required regular local input: '+p.name)
    return p.read_bytes()

def within(root,name):
    p=root/name
    need(p.resolve().is_relative_to(root.resolve()) and not any(q.is_symlink() for q in [p,*[x for x in p.parents if x!=root and x.is_relative_to(root)]]),'unsafe local artifact path')
    return p

def one(data, token, value):
    need(data.count(token)==1,'wrong exact template placeholder count '+token.decode())
    return data.replace(token,value.encode('ascii'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reviewed-pins',type=Path,required=True,help='private independently reviewed local JSON; never commit')
    p.add_argument('--reviewed-pins-sha256',required=True,help='externally verified SHA-256 for that private JSON')
    p.add_argument('--release-lock',type=Path,required=True);p.add_argument('--candidate-lock',type=Path,required=True)
    p.add_argument('--artifact-dir',type=Path,required=True,help='private directory holding exact local kit/firmware/module/APK/delta inputs')
    p.add_argument('--output',type=Path,required=True,help='new private destination containing rendered host sources only')
    p.add_argument('--template-dir',type=Path,default=Path(__file__).resolve().parent/'host')
    a=p.parse_args();raw=regular(a.reviewed_pins)
    need(HEX.fullmatch(a.reviewed_pins_sha256) and H(raw)==a.reviewed_pins_sha256,'reviewed pins digest mismatch')
    L=strict_json(raw);need(set(L)=={'schema','pins','release_lock_sha256','candidate_lock_sha256','rendered_sha256'} and L['schema']=='r15-host-source-render-v1','private render lock schema')
    release_raw=regular(a.release_lock);candidate_raw=regular(a.candidate_lock)
    need(H(release_raw)==L['release_lock_sha256'] and H(candidate_raw)==L['candidate_lock_sha256'],'private release/candidate lock digest mismatch')
    release=strict_json(release_raw);candidate=strict_json(candidate_raw);pins=L['pins']
    templates={n:regular(within(a.template_dir,n)) for n in HOST_FILES}
    expected={m.decode() for b in templates.values() for m in PIN.findall(b)}
    need(set(pins)==expected,'reviewed pin set mismatch; never use invented defaults')
    for k,v in pins.items():
        if k.endswith('_SHA256'):need(isinstance(v,str) and HEX.fullmatch(v),'invalid digest pin '+k)
        else:need(k in ('DELTA_RECORDS','DELTA_BYTES') and type(v) is int and v>0,'invalid numeric pin '+k)
    need(pins['DELTA_BYTES']==4100*pins['DELTA_RECORDS'],'delta geometry mismatch')
    need(release['format']==1 and release['status']=='R15_DIAGNOSTIC_LOCKED' and release['kernel_release']=='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r15-joint','wrong reviewed R15 release')
    need(release['vendor']=={'bytes':941215744,'sha256':pins['VENDOR_TARGET_SHA256']},'wrong reviewed vendor target')
    need(release['sources']=={'R13':{'sha256':pins['VENDOR_BASE_SHA256'],'delta_sha256':pins['VENDOR_FORWARD_SHA256'],'delta_bytes':pins['DELTA_BYTES'],'records':pins['DELTA_RECORDS']}},'wrong reviewed R13 source/delta')
    need(release['kit']['1-loader.img']['sha256']==pins['LOADER_SHA256'] and release['kit']['2-ram.img']['sha256']!=pins['BASE_RAM_SHA256'],'wrong boot pair')
    need(candidate['reviewed'] is True and candidate['schema']==1 and candidate['kernel_release']==release['kernel_release'] and candidate['dt_mode']=='direct-disabled' and str(candidate['profile'])=='456' and set(candidate['files'])==set(CANDIDATE_FILES),'wrong reviewed candidate schema/paths')
    data={n:PIN.sub(lambda m:str(pins[m[1].decode()]).encode('ascii'),b) for n,b in templates.items()}
    data['Common.ps1']=one(data['Common.ps1'],b'__RELEASE_LOCK_SHA__',H(release_raw));common=H(data['Common.ps1'])
    for n in ('Boot.ps1','Flash.ps1','Test-R15-Camera.ps1','Test-R15-Joint.ps1','Test-R15-Joint-ForceAwake.ps1'):
        data[n]=one(data[n],b'__COMMON_SHA__',common)
    for n in ('Test-R15-Joint.ps1','Test-R15-Joint-ForceAwake.ps1'):
        data[n]=one(data[n],b'__CANDIDATE_SHA__',H(candidate_raw))
    data['Test-R15-Joint-ForceAwake.ps1']=one(data['Test-R15-Joint-ForceAwake.ps1'],b'__RUNNER_SHA__',H(data['Test-R15-Joint.ps1']))
    need(all(not UNRESOLVED.search(b) for b in data.values()),'unrendered marker')
    # Independently reviewed hashes cover every resulting host source. A source
    # edit cannot be smuggled via a self-consistent runtime lock alone.
    need(set(L['rendered_sha256'])==set(HOST_FILES) and all(H(b)==L['rendered_sha256'][n] for n,b in data.items()),'rendered host differs from reviewed exact source')
    for n,want in candidate['files'].items():
        b=data[n] if n in data else regular(within(a.artifact_dir,n))
        need(H(b)==want,'candidate input mismatch: '+n)
    for n,row in release['kit'].items():
        need(n in ('1-loader.img','2-ram.img'),'unknown boot payload');b=regular(within(a.artifact_dir,'kit/'+n));need(len(b)==row['bytes'] and H(b)==row['sha256'],'boot payload mismatch')
    b=regular(within(a.artifact_dir,'r13-to-r15.delta.bin'))
    need(len(b)==pins['DELTA_BYTES'] and H(b)==pins['VENDOR_FORWARD_SHA256'],'forward delta mismatch')
    need(not a.output.exists() and a.output.parent.is_dir(),'fresh output directory required')
    a.output.mkdir(mode=0o700)
    for n,b in data.items():
        f=a.output/n;f.parent.mkdir(parents=True,exist_ok=True)
        with f.open('xb') as o:o.write(b)
        need(H(f.read_bytes())==H(b),'rendered file readback')
    print('PASS: all host source templates rendered and independently reviewed input hashes validated. No device operation.')
if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,OSError,TypeError) as e:raise SystemExit('STOP: '+str(e)) from None
