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
p=(h/'Probe-Venus.ps1').read_text();q=(h/'Review-Venus-Sequence.ps1').read_text()
assert sha(a) in p and sha(b) in p
assert 'HFI_READY_UNVERIFIED_FRAME profile=' in p and 'HFI_READY_UNVERIFIED_FRAME profile=' in q
assert all(x in q for x in ['KnownBaseline','CandidateBaseline','Enumerated','DecoderReady','Decode','Camera','Recovery','GREADY','GFAIL_STOP','flame_sm8150_qtbl'])
assert 'flame_venus_gate/parameters/enumerate' in p and 'flame_venus_gate/parameters/enumerate' in q
assert '4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8' in q
# Catch accidental executable device mutations; docs/comments intentionally mention these.
for name,s in [('probe',p),('review',q)]:
 for pat in [r"(?i)@\('shell','(?:insmod|modprobe|rmmod|setenforce|mount|reboot|dd|setprop)'",r"(?im)^\s*&?\s*(?:fastboot(?:\.exe)?|insmod|modprobe|rmmod|setenforce)\b",r"(?i)@\('root'[,)]"]:
  assert not re.search(pat,s),(name,pat)
t=json.loads((h/'candidate-lock.template.json').read_text())
assert t['reviewed'] is False and t['dt_mode']=='direct-disabled' and all(not re.fullmatch('[0-9a-f]{64}',x) for x in t['files'].values())
print('Original H264 320x192 24 frames, no audio/B frames; AArch64 NX/RELRO/NOW libc/libdl only; artifact hash locks and offline phase/forbidden-command contracts PASS')
print('ARM64',a.stat().st_size,sha(a),'fixture',b.stat().st_size,sha(b))
