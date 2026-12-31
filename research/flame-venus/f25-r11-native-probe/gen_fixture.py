#!/usr/bin/env python3
"""Original generated calibration pattern, no external video/audio assets."""
from pathlib import Path as P
import hashlib,subprocess as S,tempfile,json
H=P(__file__).resolve().parent
W,HGT,N,FPS=320,192,24,8
def scs(b):
 out=[];i=0
 while i+3<=len(b):
  if b[i:i+4]==b'\0\0\0\1':out.append((i,4));i+=4
  elif b[i:i+3]==b'\0\0\1':out.append((i,3));i+=3
  else:i+=1
 return out
def fnv(b):
 x=14695981039346656037
 for k in b:x=((x^k)*1099511628211)&0xffffffffffffffff
 return x
with tempfile.TemporaryDirectory(prefix='venus-original-') as t:
 t=P(t);raw=t/'original.yuv';ref=t/'reference.yuv';encoded=t/'fixture.h264'
 with raw.open('wb') as f:
  for n in range(N):
   y=bytearray(W*HGT)
   lum=[24+7*n,205-5*n,40+(13*n)%168,48+(17*n)%160]
   for line in range(HGT):
    for x in range(W):
     y[line*W+x]=lum[(line>=HGT//2)*2+(x>=W//2)] if not (8<=line<16 and 8+4*n<=x<16+4*n) else 235
   # Chroma includes a unique moving pattern but acceptance uses luma only.
   f.write(y);f.write(bytes([90+(n*3)%60])*(W*HGT//4));f.write(bytes([145+(n*5)%60])*(W*HGT//4))
 S.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-f','rawvideo','-pix_fmt','yuv420p','-s',f'{W}x{HGT}','-r',str(FPS),'-i',raw,'-an','-frames:v',str(N),'-c:v','libx264','-threads','1','-profile:v','baseline','-level:v','3.0','-preset','ultrafast','-tune','zerolatency','-crf','16','-x264-params','aud=1:keyint=48:min-keyint=48:scenecut=0:bframes=0:ref=1:repeat-headers=1','-f','h264',encoded],check=True)
 S.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-threads','1','-c:v','h264','-i',encoded,'-an','-vsync','0','-pix_fmt','yuv420p','-f','rawvideo',ref],check=True)
 b=encoded.read_bytes();r=ref.read_bytes();assert len(r)==N*W*HGT*3//2
 start=scs(b);aud=[o for o,h in start if (b[o+h]&31)==9];assert len(aud)==N and aud[0]==0
 assert sum((b[o+h]&31)==5 for o,h in start)==1
 bounds=aud+[len(b)]
 rows=[]
 for n in range(N):
  y=r[n*W*HGT*3//2:n*W*HGT*3//2+W*HGT]
  means=[]
  for cy in [HGT//4,3*HGT//4]:
   for cx in [W//4,3*W//4]:
    vals=[y[yy*W+xx] for yy in range(cy-4,cy+4) for xx in range(cx-4,cx+4)]
    means.append((sum(vals)+32)//64)
  nals=[b[o+h]&31 for o,h in start if bounds[n]<=o<bounds[n+1]]
  assert nals[0]==9 and sum(x in (1,5) for x in nals)==1
  rows.append(dict(offset=bounds[n],size=bounds[n+1]-bounds[n],means=means,nals=nals))
 # Every frame's 4 means must be separable even with +/- 6 tolerance.
 for i,a in enumerate(rows):
  for q in rows[:i]:assert max(abs(x-y) for x,y in zip(a['means'],q['means']))>12
 (H/'fixture.h264').write_bytes(b)
 (H/'fixture_expected.h').write_text('''/* Generated from the original pattern's software reference, not a runtime decoder. */
#ifndef FLAME_FIXTURE_EXPECTED_H
#define FLAME_FIXTURE_EXPECTED_H
#include <stdint.h>
#define FIX_W %d
#define FIX_H %d
#define FIX_N %d
#define FIX_FPS %d
#define FIX_SIZE %d
#define FIX_FNV UINT64_C(0x%016x)
static const struct fixture_au {uint32_t offset,size; uint8_t y[4];} fixture_aus[FIX_N]={
%s
};
#endif
'''%(W,HGT,N,FPS,len(b),fnv(b),',\n'.join(' {%d,%d,{%s}}'%(q['offset'],q['size'],','.join(map(str,q['means']))) for q in rows)))
 (H/'fixture_manifest.json').write_text(json.dumps(dict(width=W,height=HGT,frames=N,fps=FPS,codec='h264 baseline, AnnexB, AUD, no B frames, no audio',sha256=hashlib.sha256(b).hexdigest(),size=len(b),frame_aus=rows),indent=2)+'\n')
 print('Original fixture',len(b),'bytes',N,'separable frames',hashlib.sha256(b).hexdigest())
