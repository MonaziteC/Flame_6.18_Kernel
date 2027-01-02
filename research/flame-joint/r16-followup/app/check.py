"""Independent readback for the nonprivileged app. No kernel or hardware claim."""
import hashlib,json,re,subprocess,sys
from pathlib import Path

def need(b,why):
    if not b: raise ValueError(why)
def check(d):
    lines=(d/'events.txt').read_text().splitlines()
    m=re.fullmatch(r'component=c2\.flame\.venus\.(avc|hevc)\.encoder\.(640x480|1280x720)',lines[0])
    need(m,'component')
    w,h=map(int,m[2].split('x'))
    es=d/'out.es'
    need(0<es.stat().st_size<64*1024*1024,'stream size')
    data=es.read_bytes()
    digest=hashlib.sha256(data).hexdigest()
    need(lines[-1]=='CLOSED frames=24 eos=1 sha256='+digest,'cleanup or hash')
    offset=frames=0
    ended=False
    for line in lines[1:-1]:
        need(not ended,'after EOS')
        ts,n,flags=map(int,line.split())
        need(not flags&~7 and 0<=n<=8*1024*1024 and offset+n<=len(data),'extent/flags')
        ended=bool(flags&4)
        if n and not flags&2:
            need(ts==1000000+33333*frames and (frames or flags&1),'timestamp/key')
            frames+=1
        need(n>0 or ended,'empty output')
        offset+=n
    need(offset==len(data) and frames==24 and ended,'frame/byte count or EOS')
    fmt='h264' if m[1]=='avc' else 'hevc'
    params=['-v','error','-f',fmt]
    stream=json.loads(subprocess.check_output(['ffprobe',*params,'-show_streams','-of','json',str(es)],timeout=30))['streams']
    need(len(stream)==1,'track count')
    s=stream[0]
    need((s['width'],s['height'],s['codec_name'])==(w,h,fmt),'geometry/codec')
    need(s['profile']==('Constrained Baseline' if fmt=='h264' else 'Main') and
         0<s['level']<=(31 if fmt=='h264' else 93) and s['has_b_frames']==0,'profile/level/reordering')
    raw=subprocess.check_output(['ffmpeg','-nostdin','-xerror',*params,'-i',str(es),'-pix_fmt','yuv420p','-f','rawvideo','-'],timeout=60)
    size=w*h*3//2
    need(len(raw)==24*size,'decoded size')
    for i in range(24):
        for plane,(base,pitch,height) in enumerate(((0,w,h),(w*h,w//2,h//2),(5*w*h//4,w//2,h//2))):
            for x in range(2):
                for y in range(2):
                    pos=i*size+base+(height*(2*y+1)//4)*pitch+(pitch*(2*x+1)//4)
                    expected=[48+64*x+40*y+3*i,96+48*x,96+48*y][plane]
                    errors=[abs(raw[pos+r*pitch+c]-expected) for r in range(-8,8) for c in range(-8,8)]
                    need(max(errors)<=16 and sum(errors)<=8*256,'pixel mismatch')
    return dict(scope='APP_BYTES_ONLY_REQUIRES_INDEPENDENT_DEVICE_AND_KERNEL_EVIDENCE',sha256=digest,frames=frames)
if __name__=='__main__':print(json.dumps(check(Path(sys.argv[1]))))
