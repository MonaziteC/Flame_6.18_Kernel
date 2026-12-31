#!/usr/bin/env python3
"""Freeze the exact R11 native + local Codec2 test and device payload locks."""
import argparse, json, hashlib, re
from pathlib import Path
H=lambda b:hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--host',type=Path,required=True);p.add_argument('--vendor-map',type=Path,required=True);p.add_argument('--with-camera',action='store_true');a=p.parse_args()
 o=a.out;r=json.loads((o/'release-lock.json').read_text());v=json.loads(a.vendor_map.read_text())
 b=['modules/flame_venus_gate.ko','modules/venus-core.ko','modules/venus-dec.ko','Venus/Probe-Venus.ps1','Venus/venus_probe','Venus/fixture.h264','Venus/venus-firmware.sha256','SensorGuard.ps1','SensorIntegration.ps1','MotionStep.ps1','motion/flame-r11-motion','C2/LocalCodec2.ps1']
 if a.with_camera:b+=['Test-R11-Camera.ps1','Camera/FlameYuvProof.apk']
 assert len(v) <= 64 and '/vendor/bin/flame_c2_probe' in v and v['/vendor/bin/flame_c2_probe']=='037085f4bd9ba9de8249b8c6e9093a8242c8015010a060e611ebe200146ffe33'
 assert all(re.fullmatch(r'/vendor/[A-Za-z0-9_./@-]+',k) and '..' not in k and re.fullmatch(r'[0-9a-f]{64}',z) for k,z in v.items())
 files={n:H((o/n).read_bytes()) for n in b}
 assert files['Venus/venus_probe']=='246c2208a0c1f9a999a7b4ba5ebd7fbcf7b17ccb3e90243ccc9729405f3c2e1e'
 assert files['Venus/fixture.h264']=='57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd'
 assert files['modules/flame_venus_gate.ko']=='36df2e4c22db99735f089a95070ad8e5cd59d2df557b791ea8f78b935fa1529d'
 m=dict(schema=1,reviewed=True,kernel_release=r['kernel_release'],dt_mode='direct-disabled',profile='456',files=files,vendor_payloads=v)
 data=(json.dumps(m,indent=2)+'\n').encode();assert 100<len(data)<8192;(o/'candidate-lock.json').write_bytes(data)
 s=a.host.read_text();assert s.count('__R11_COMMON_SHA256__')==1 and s.count('__R11_CANDIDATE_SHA256__')==1
 s=s.replace('__R11_COMMON_SHA256__',H((o/'Common.ps1').read_bytes())).replace('__R11_CANDIDATE_SHA256__',H(data))
 assert '__R11_' not in s
 (o/'Test-R11-Venus.ps1').write_text(s,encoding='utf8')
 print('candidate-lock',H(data),'test host',H((o/'Test-R11-Venus.ps1').read_bytes()))
if __name__=='__main__':main()
