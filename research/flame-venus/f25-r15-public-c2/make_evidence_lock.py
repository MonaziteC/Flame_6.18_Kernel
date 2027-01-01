#!/usr/bin/env python3
"""Generate a separate PRIVATE candidate lock from reviewed receipts and exact built files.
Public source remains disabled. No device I/O, no logging contents, no auto enable.
"""
from pathlib import Path
import argparse,hashlib,json,re,zipfile
p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);p.add_argument('output',type=Path);p.add_argument('--reviewed-public-qualification',action='store_true',required=True);a=p.parse_args()
d=json.loads(a.manifest.read_text());assert d['scope']=='passive-awake-public-avc-only'
def digest(x):
 h=hashlib.sha256()
 with x.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def pinned(k):
 q=d['inputs'][k];path=Path(q['path']);assert path.is_file() and not path.is_symlink() and digest(path)==q['sha256'],k
 return path
for k in d['inputs']:pinned(k)
native=json.loads(pinned('native_result').read_text(encoding='utf-8-sig'));r=native['native_result']
assert native['status']=='PASS_HW_DECODE' and native['probe_exit']==0 and native['same_boot'] is True and native['enforcing_after']=='Enforcing' and native['actual_firmware_end_count']==1 and native['firmware_release_verified'] is True and native['cleanup_allowed'] is True
assert native['fixture_sha256']=='57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd' and all(r[k]==24 for k in ('submitted','consumed','frames','matched','ts_matches')) and all(r[k]==1 for k in ('source','stop','last','eos','cleaned'))
assert 'RESULT status=PASS_HW_DECODE code=0 stage=complete submitted=24 consumed=24 frames=24 matched=24 ts_matches=24 source=1 stop=1 last=1 eos=1 cleaned=1' in pinned('native_stdout').read_text(encoding='utf-8-sig')
native_end=pinned('native_end').read_text(encoding='utf-8-sig').strip()
end_regex=r'^\[\s*([0-9]+\.[0-9]+)\] qcom-venus aa00000.video-codec: SM8150 decoder release outcome=END status=0$';m=re.fullmatch(end_regex,native_end);assert m
with zipfile.ZipFile(pinned('private_c2_zip')) as z:
 assert z.testzip() is None
 def item(name):
  x=[x for x in z.namelist() if x.replace('\\','/').split('/')[-1]==name];assert len(x)==1,name
  return z.read(x[0]).decode('utf-8-sig')
 c=json.loads(item('summary.json'));st=json.loads(item('local-c2-output-stages.json'));s=json.loads(item('sensor-stability.json'))
 assert c['status']=='PASS_PRIVATE_CODEC2_24' and c['native_status']=='PASS_NATIVE_VENUS_24' and c['local_codec2']=='PASS_LOCAL_CODEC2_24' and c['local_c2_child_exit']==0 and c['local_c2_end_ack_count']==1 and c['boot_id']==native['boot_id'] and c['node']==native['node'] and c['profile']==native['profile']=='456' and c['android_codec2']=='OFF_UNPROVEN' and c['sensor_stability']=='PASS_AWAKE_OBSERVED_WINDOW'
 assert st['capture_payloads']==24 and not st['failure_stage_lines'] and all(st[k]==1 for k in ('csd_held','first_au_merged','initial_streamon_four','csd_actual_dqbuf','source_events','capture_ready','actual_eos_events','ioctl_close_ok'))
 assert s['status']=='PASS_OBSERVED_SENSOR_STABILITY' and all(not x['Counts'] and not x['Error'] for x in s['monitors'])
 n=re.fullmatch(end_regex,item('local-c2-end-ack.txt').strip());assert n and float(n[1])>float(m[1])
kernel=d['kernel_release'];assert re.fullmatch(r'6\.18\.[a-zA-Z0-9.-]+',kernel)
modules=['flame_venus_gate.ko','venus-core.ko','venus-dec.ko'];firmware=['venus.mdt']+[f'venus.b0{i}' for i in range(5)]
fw={line.split()[1]:line.split()[0] for line in pinned('firmware_manifest').read_text().splitlines() if line.strip()};assert set(fw)==set(firmware)
for h in fw.values():assert re.fullmatch('[0-9a-f]{64}',h)
modrows=','.join('{"'+f'/vendor/lib/modules/flame-public/{k}'+'","'+d['inputs'][k]['sha256']+'"}' for k in modules)
fwrows=','.join('{"'+f'/vendor/firmware/{k}'+'","'+fw[k]+'"}' for k in firmware)
text=f'''// PRIVATE evidence-derived first explicit qualification lock; no automatic launch.
#include "PublicEvidenceLock.h"
#include <linux/v4l2-controls.h>
namespace flame::public_c2 {{
const bool kEnabled=true;
const char kKernel[]="{kernel}";
const char kNativeEvidenceSha256[]="{d['inputs']['native_archive']['sha256']}";
const char kLocalC2EvidenceSha256[]="{d['inputs']['private_c2_zip']['sha256']}";
const uint32_t kWidth=320,kHeight=192,kFps=8;
const uint32_t kV4L2Profile=V4L2_MPEG_VIDEO_H264_PROFILE_CONSTRAINED_BASELINE;
const uint32_t kV4L2Level=V4L2_MPEG_VIDEO_H264_LEVEL_3_0;
const FilePin kModules[]={{ {modrows} }};
const FilePin kFirmware[]={{ {fwrows} }};
}}
'''
assert a.output.name=='PublicEvidenceLock.cpp' and not a.output.exists();a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(text)
print('PASS reviewed native + independent private C2 END evidence, exact kernel/modules/firmware manifest, awake-only lock generated (no device)')
