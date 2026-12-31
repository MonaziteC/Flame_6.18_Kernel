#!/usr/bin/env python3
"""Artifact and source contract checks. No ADB or module action."""
from pathlib import Path as P
import subprocess as S,re,json,hashlib
h=P(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def out(*a):return S.check_output([str(x) for x in a],text=True)
b=h/'fixture.h264';m=json.loads((h/'fixture_manifest.json').read_text())
assert len(b.read_bytes())==m['size'] and sha(b)==m['sha256']
f=json.loads(out('ffprobe','-v','error','-count_frames','-show_streams','-of','json',b))['streams']
assert len(f)==1 and f[0]['codec_name']=='h264' and f[0]['width']==320 and f[0]['height']==192 and f[0]['nb_read_frames']=='24' and f[0]['has_b_frames']==0
assert sum(x['size'] for x in m['frame_aus'])==m['size'] and len(m['frame_aus'])==24
a=h/'venus_probe';e=out('readelf','-Whd','-l',a)
assert 'AArch64' in e and 'ELF64' in e and 'DYN' in e and 'GNU_RELRO' in e and 'BIND_NOW' in e
assert not re.search(r'GNU_STACK[^\n]*RWE|\((RPATH|RUNPATH|TEXTREL)\)',e)
assert set(re.findall(r'\(NEEDED\).*?\[([^]]+)\]',e))=={'libc.so','libdl.so'}
sy=out('readelf','--dyn-syms','-W',a)
assert not any(x in sy for x in ['avcodec','AMediaCodec','MediaCodec','avformat','swscale'])
print('Original H264 320x192, 24 frames, no audio/B frames; AArch64 NX/RELRO/NOW libc/libdl only, no software decoder imports. Probe-only offline proof, not hardware.')
print('ARM64',a.stat().st_size,sha(a),'fixture',b.stat().st_size,sha(b))
