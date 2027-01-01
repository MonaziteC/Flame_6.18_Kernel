#!/usr/bin/env python3
"""Create or verify a private R15 ZIP from reviewed, local artifact bytes only.
No fetching, device action, persistent image builds, or publishing.
"""
import argparse, hashlib, io, json, re, zipfile
from pathlib import Path
from render_host import HOST_FILES, need, H, regular, within, strict_json
ARTIFACTS=(
    'release-lock.json','candidate-lock.json','kit/1-loader.img','kit/2-ram.img',
    'kit/REPACK-VERIFICATION.json','r13-to-r15.delta.bin','r15-to-r13.delta.bin',
    'evidence/vendor-receipt.json','modules/flame_venus_gate.ko','modules/venus-core.ko',
    'modules/venus-dec.ko','Venus/venus-firmware.sha256','Camera/FlameYuvProof.apk',
    'Public/FlamePublicAvcProof.apk','Check-R15-Airbrush.py','r13_evidence_base.py',
    'r15-airbrush-reference.dtb','README.zh-CN.txt',
)
HEX=re.compile(r'^[a-f0-9]{64}$')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rendered-host',type=Path,required=True);p.add_argument('--artifact-dir',type=Path,required=True)
    p.add_argument('--reviewed-package-lock',type=Path,required=True);p.add_argument('--reviewed-package-lock-sha256',required=True)
    p.add_argument('--output',type=Path,help='fresh PRIVATE ZIP; omit to verify only')
    a=p.parse_args();raw=regular(a.reviewed_package_lock)
    need(HEX.fullmatch(a.reviewed_package_lock_sha256) and H(raw)==a.reviewed_package_lock_sha256,'independent package lock digest')
    L=strict_json(raw);need(set(L)=={'schema','files','zip_sha256','zip_bytes'} and L['schema']=='r15-private-package-v1','package lock schema')
    expected=set(HOST_FILES)|set(ARTIFACTS);need(set(L['files'])==expected and len(expected)==30,'exact 30 payload files')
    files={}
    for n in sorted(expected):
        root=a.rendered_host if n in HOST_FILES else a.artifact_dir
        b=regular(within(root,n));row=L['files'][n]
        need(set(row)=={'sha256','bytes'} and HEX.fullmatch(row['sha256']) and len(b)==row['bytes'] and H(b)==row['sha256'],'reviewed artifact mismatch '+n)
        files[n]=b
    files['SHA256SUMS']=(''.join(H(b)+'  '+n+'\n' for n,b in sorted(files.items()))).encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for n,b in sorted(files.items()):
            zi=zipfile.ZipInfo('Flame-R15/'+n,(2027,1,1,0,0,0));zi.create_system=3;zi.external_attr=0o100644<<16
            z.writestr(zi,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    data=out.getvalue();need(H(data)==L['zip_sha256'] and len(data)==L['zip_bytes'],'archive differs from independently reviewed ZIP')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        need(z.testzip() is None and set(z.namelist())=={'Flame-R15/'+n for n in files},'ZIP inventory/CRC')
        need(all(z.read('Flame-R15/'+n)==b for n,b in files.items()),'ZIP content readback')
    if a.output:
        need(not a.output.exists() and a.output.parent.is_dir(),'fresh private archive destination')
        with a.output.open('xb') as f:f.write(data)
        need(H(a.output.read_bytes())==L['zip_sha256'],'archive write readback')
    print('PASS: exactly reviewed 31-member private ZIP; no device operation.')
if __name__=='__main__':
    try:main()
    except (ValueError, KeyError, OSError,TypeError) as e:raise SystemExit('STOP: '+str(e)) from None
