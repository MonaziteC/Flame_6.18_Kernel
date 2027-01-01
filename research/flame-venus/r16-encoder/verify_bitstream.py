#!/usr/bin/env python3
"""Independent software decoding of exact native encoded output; no hardware claim from mocks."""
import argparse, hashlib, json, pathlib, re, subprocess, tempfile
FRAMES=24
def run(args):
 return subprocess.run(args,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90).stdout
def hashfile(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def req(cond,msg):
 if not cond: raise ValueError(msg)
def validate(codec,w,h,es,output,kernel,synthetic=False):
 raw=pathlib.Path(output).read_text()
 kr=pathlib.Path(kernel).read_text()
 req(len(re.findall(r'^BEGIN codec='+codec+rf' geometry={w}x{h} fps=30 frames=24$',raw,re.M))==1,'missing/duplicate BEGIN')
 rows=re.findall(r'^FRAME index=(\d+) pts_us=(\d+) bytes=(\d+) flags=([0-9a-fA-F]+)$',raw,re.M)
 req(len(rows)==24,'not 24 native encoded frame records')
 req(all(int(i)==j and int(t)==1000000+33333*j and int(n)>0 and not(int(f,16)&0x40) for j,(i,t,n,f) in enumerate(rows)),'frame order/PTS/size/error')
 req(len(re.findall(r'^EOS payload=\d+$',raw,re.M))==1,'not unique actual EOS')
 sets=6 if codec=='avc' else 7
 req(len(re.findall(r'^NATIVE_RESULT PASS coded=24 input_returned=25 eos=1 eos_returned=1 sets='+str(sets)+r' cleanup=ioctl_ok$',raw,re.M))==1,'native cleanup/EOS result missing')
 req(not re.search(r'^FAIL|^NATIVE_RESULT FAIL',raw,re.M),'native failure')
 # Caller supplies START→END kernel window from real live log, not an aggregate of old sessions.
 req(len(re.findall(r'SM8150 encoder release outcome=END status=0(?:\s|$)',kr))==1,'unique actual firmware END absent')
 req(not re.search(r'SM8150 encoder release (?:failed|outcome=(?:ABORT|PAS_STOPPED|QUARANTINED))|HFI_ERR_SYS_FATAL|watchdog timeout',kr,re.I),'kernel hardware/cleanup error')
 data=pathlib.Path(es).read_bytes();req(0<len(data)<64*1024*1024,'invalid bitstream size')
 fmt='h264' if codec=='avc' else 'hevc'
 j=json.loads(run(['ffprobe','-v','error','-f',fmt,'-show_streams','-show_frames','-select_streams','v:0','-of','json',str(es)]))
 sv=j['streams']; frames=j['frames']
 req(len(sv)==1 and sv[0]['codec_name']==fmt and (sv[0]['width'],sv[0]['height'])==(w,h),'decoded geometry/codec')
 req(sv[0].get('profile') in (('Constrained Baseline',) if codec=='avc' else ('Main',)),'unexpected encoded profile '+str(sv[0].get('profile')))
 req(int(sv[0]['level'])<=(31 if codec=='avc' else 93),'higher than declared level')
 req(len(frames)==24 and all((f['width'],f['height'])==(w,h) for f in frames),'decoded frame count/geometry')
 req(frames[0]['key_frame']==1,'first frame not key')
 yuv=run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','1','-f',fmt,'-i',str(es),'-f','rawvideo','-pix_fmt','yuv420p','-'])
 sz=w*h*3//2;req(len(yuv)==24*sz,'decoded raw byte count')
 # center 16x16 at each quadrant, all Y/U/V; avoids edges altered by ordinary chroma subsampling.
 max_mean=0.0;max_abs=0
 for i in range(24):
  plane=yuv[i*sz:(i+1)*sz]
  for cw,ch,base,stride in [(w,h,0,w),(w//2,h//2,w*h,w//2),(w//2,h//2,w*h+w*h//4,w//2)]:
   for qy in range(2):
    for qx in range(2):
     x=(2*qx+1)*cw//4;y=(2*qy+1)*ch//4
     ref=48+64*qx+40*qy+3*i if base==0 else (96+48*qx if base==w*h else 96+48*qy)
     d=[abs(plane[base+(y+dy)*stride+x+dx]-ref) for dy in range(-8,8) for dx in range(-8,8)]
     mean=sum(d)/len(d);max_mean=max(max_mean,mean);max_abs=max(max_abs,max(d))
     req(mean<=8 and max(d)<=16,f'pixel mismatch frame{i} plane{base} quadrant{qx},{qy} mean{mean:.2f} max{max(d)}')
 return {'scope':'SOFTWARE_POSITIVE_FIXTURE_NOT_HARDWARE' if synthetic else 'ENCODED_BITSTREAM_VALIDATED_REQUIRES_HOST_PROVENANCE','codec':codec,'profile':sv[0]['profile'],'level':sv[0]['level'],'size':[w,h],'frames':24,'pts':24,'native_cleanup':'ioctl_ok','kernel_END_count':1,'max_center_mean_abs':max_mean,'max_center_abs':max_abs,'sha256':{'es':hashfile(es),'stdout':hashfile(output),'kernel':hashfile(kernel)}}
def selftest():
 with tempfile.TemporaryDirectory() as d:
  p=pathlib.Path(d);w,h=640,480
  yuv=bytearray()
  for i in range(24):
   yuv.extend(48+64*(x>=w//2)+40*(y>=h//2)+3*i for y in range(h) for x in range(w))
   yuv.extend(96+48*(x>=w//4) for y in range(h//2) for x in range(w//2))
   yuv.extend(96+48*(y>=h//4) for y in range(h//2) for x in range(w//2))
  (p/'raw').write_bytes(yuv)
  results=[]
  for codec,fmt,enc,opts,sets in [('avc','h264','libx264',['-profile:v','baseline','-level','3.1'],6),('hevc','hevc','libx265',['-profile:v','main','-x265-params','pools=1:frame-threads=1:level-idc=3.1'],7)]:
   run(['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pix_fmt','yuv420p','-video_size',f'{w}x{h}','-framerate','30','-i',str(p/'raw'),'-c:v',enc,'-threads','1','-g','30','-bf','0','-b:v','2000000',*opts,'-f',fmt,str(p/codec)])
   text=f'BEGIN codec={codec} geometry={w}x{h} fps=30 frames=24\n' + ''.join(f'FRAME index={i} pts_us={1000000+33333*i} bytes=1 flags=0\n' for i in range(24)) + f'EOS payload=0\nNATIVE_RESULT PASS coded=24 input_returned=25 eos=1 eos_returned=1 sets={sets} cleanup=ioctl_ok\n'
   def check_negative(name,es=p/codec,stdout=text,kr='SM8150 encoder release outcome=END status=0\n'):
    (p/'log').write_text(stdout);(p/'kernel').write_text(kr)
    try:validate(codec,w,h,es,p/'log',p/'kernel',True)
    except (ValueError, subprocess.CalledProcessError):return name
    raise AssertionError(f'negative accepted: {name}')
   (p/'log').write_text(text);(p/'kernel').write_text('SM8150 encoder release outcome=END status=0\n')
   results.append(validate(codec,w,h,p/codec,p/'log',p/'kernel',True))
   results[-1]['negative_tests']=[check_negative('missing frame',stdout=text.replace('FRAME index=0 pts_us=1000000 bytes=1 flags=0\n','')),check_negative('wrong pts',stdout=text.replace('1000000 bytes','1000001 bytes',1)),check_negative('duplicate END',kr='SM8150 encoder release outcome=END status=0\n'*2),check_negative('wrong END direction',kr='SM8150 decoder release outcome=END status=0\n'),check_negative('abort',kr='SM8150 encoder release outcome=ABORT status=-1\n')]
  return results
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--selftest',action='store_true');ap.add_argument('--codec',choices=['avc','hevc']);ap.add_argument('--size',choices=['640x480','1280x720']);ap.add_argument('--bitstream',type=pathlib.Path);ap.add_argument('--native-log',type=pathlib.Path);ap.add_argument('--kernel-window',type=pathlib.Path);a=ap.parse_args()
 if a.selftest:print(json.dumps(selftest(),indent=2));print('SOFTWARE FIXTURE ONLY: no physical hardware test performed')
 else:
  if not all((a.codec,a.size,a.bitstream,a.native_log,a.kernel_window)):ap.error('all native evidence arguments required')
  w,h=map(int,a.size.split('x'));print(json.dumps(validate(a.codec,w,h,a.bitstream,a.native_log,a.kernel_window),indent=2))
