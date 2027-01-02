"""Software-only ffmpeg fixtures. No device, receipt generation or registration."""
from review import *
import subprocess,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
def run(*args):
    return subprocess.check_output(args,timeout=60)
def reject(f,*args):
    try:f(*args)
    except ValueError:return
    raise AssertionError('accepted invalid evidence')
def test(kit):
    assert identify(kit)[0] in (PIN,C2_PIN,H1_PIN,H2_PIN)
    s=dict(candidate_lock_sha256=C2_PIN,requested_plan='SDEP',
           public_decoder='PASS_EXPLICIT_PUBLIC_AVC_24',public_end_count=1)
    check_plan(C2_PIN,s)
    reject(check_plan,PIN,s)
    reject(check_plan,H1_PIN,s)
    reject(check_plan,H2_PIN,s)
    check_plan(H2_PIN,dict(s,candidate_lock_sha256=H2_PIN))
    check_plan(H1_PIN,dict(s,candidate_lock_sha256=H1_PIN))
    reject(check_plan,C2_PIN,dict(s,requested_plan='SDE'))
    reject(check_plan,C2_PIN,dict(s,public_end_count=0))
    reject(check_plan,C2_PIN,dict(s,requested_plan='SDP'))
    ns={'__name__':'fixture'}
    verifier=(kit/'Venus/verify_bitstream.py')
    assert digest(verifier)==VERIFY
    exec(compile(verifier.read_bytes(),str(verifier),'exec'),ns)
    reject(plan,2,8194);reject(plan,0,0)
    for codec,z in plan(8194,8194):
        w,h=map(int,z.split('x'))
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);es=d/'out.es';log=d/'native.stdout';kernel=d/'kernel.window'
            with (d/'raw').open('wb') as out:
                for i in range(24):
                    for a in (48+3*i,88+3*i):out.write((bytes([a])*(w//2)+bytes([a+64])*(w//2))*(h//2))
                    out.write((bytes([96])*(w//4)+bytes([144])*(w//4))*(h//2))
                    out.write(bytes([96])*(w*h//8)+bytes([144])*(w*h//8))
            avc=codec=='avc'
            opts=['libx264','-profile:v','baseline','-level','3.1'] if avc else ['libx265','-profile:v','main','-x265-params','log-level=error:pools=none:frame-threads=1:level-idc=3.1']
            fmt='h264' if avc else 'hevc'
            run('ffmpeg','-nostdin','-v','error','-f','rawvideo','-pix_fmt','yuv420p','-s',z,'-r','30','-i',str(d/'raw'),'-c:v',*opts,'-threads','1','-bf','0','-g','30','-b:v','2M' if w==640 else '4M','-f',fmt,str(es))
            sizes=run('ffprobe','-v','error','-show_entries','packet=size','-of','csv=p=0',str(es)).decode().split()
            rows=f'BEGIN codec={codec} geometry={z} fps=30 frames=24\n'
            for i,n in enumerate(sizes):rows+=f'FRAME index={i} pts_us={1000000+i*33333} bytes={n} flags=0\n'
            rows+=f'EOS payload=0\nNATIVE_RESULT PASS coded=24 input_returned=25 eos=1 eos_returned=1 sets={6 if avc else 7} cleanup=ioctl_ok\n'
            log.write_text(rows);end='[ 31.000] '+END+'\n';kernel.write_text(end)
            assert window(d,30)==31
            check_payload(d,codec)
            result=ns['validate'](codec,w,h,es,log,kernel,True)
            assert result['frames']==24
            from check import check
            events=d/'events.txt'
            events.write_text(f'component=c2.flame.venus.{codec}.encoder.{z}\n'+''.join(f'{1000000+33333*i} {n} {int(i==0)}\n' for i,n in enumerate(sizes))+'1800000 0 4\nCLOSED frames=24 eos=1 sha256='+digest(es)+'\n')
            assert check(d)['frames']==24
            events.write_text(events.read_text().replace('1800000 0 4','1800000 0 0'))
            reject(check,d)
            reject(window,d,31);kernel.write_text(end*2);reject(window,d,30)
            kernel.write_text(end+'[ 31.2] arm-smmu: fault\n');reject(window,d,30)
            log.write_text(rows.replace('bytes='+sizes[0],'bytes=1',1));reject(check_payload,d,codec)
            log.write_text(rows);es.write_bytes(es.read_bytes()+b'X');reject(check_payload,d,codec)
            print(codec,z,result['scope'],result['frames'],'frames, 6 negatives')
if __name__=='__main__':test(Path(sys.argv[1]))
