"""Host-only R14 checks; no ADB/device necessary. R13 device evidence used ONLY for PM contracts."""
import argparse, json, os, subprocess, shutil, tempfile, zipfile, hashlib,itertools
from pathlib import Path
from build_awake import build

def test(kit,log,pwsh,work):
    work=work.resolve()
    out=work/'platform-tools'/'Flame-R13';out.mkdir(parents=True)
    with zipfile.ZipFile(kit) as z:
        for n in z.namelist():
            if n.startswith('Flame-R13/') and not n.endswith('/'): # pinned source bytes from one reviewed kit
                if '..' in Path(n).parts:raise ValueError('path')
                path=out.parent/n;path.parent.mkdir(exist_ok=True,parents=True);path.write_bytes(z.read(n))
    original=build(kit,out)
    assert original==build(kit,work/'second')
    with zipfile.ZipFile(log) as z:
        names=z.namelist()
        for tail,where in [('115-sleep-counters-before-1.out','pm-before.txt'),('143-sleep-counters-after-1.out','pm-after.txt')]:
            work.joinpath(where).write_bytes(z.read(next(x for x in names if x.endswith(tail))))
        lines=itertools.chain.from_iterable(z.read(n).decode(errors='replace').splitlines() for n in names if n.endswith('.out') and 'dmesg' in n)
        error=next(l for l in lines if 'dpm_run_callback()' in l and 'returns -16' in l)
        work.joinpath('actual-error-line.txt').write_text(error)
    fixture=out.parent/'adb.exe'
    assert os.name!='nt','offline stub command below is for isolated POSIX fixture only'
    fixture.write_text('#!/bin/sh\necho HOST_FIXTURE_NO_DEVICE\nexit 93\n');fixture.chmod(0o755)
    env={**os.environ,**{x:str(work/x.lower()) for x in ['XDG_CACHE_HOME','XDG_CONFIG_HOME','XDG_DATA_HOME']}}
    def run(args):
        a=subprocess.run([str(pwsh),'-NoProfile','-NonInteractive','-File',*map(str,args)],env=env,capture_output=True,text=True,timeout=35)
        if a.stderr: print(a.stderr[-2000:])
        return a
    p=run([Path(__file__).parent/'test_awake.ps1','-Kit',out,'-Work',work])
    assert not p.returncode,p.stdout
    print(p.stdout.strip())
    args=[out/'Test-R14-Venus-Awake.ps1','-Serial','HOSTFIXTURE','-Reviewed']
    def smoke(expect):
        p=run(args)
        logs=sorted((out/'VenusLogs').glob('*/summary.json'),key=lambda e:e.stat().st_mtime_ns)
        report=json.loads(logs[-1].read_text(encoding='utf-8-sig')) if logs else {'error':p.stdout}
        assert p.returncode==1 and expect in report.get('reason',''),(p.stdout,report)
        assert report['native_status']=='NOT_TESTED' and report['sensor_sleep']=='NOT_TESTED' and report['local_codec2']=='NOT_TESTED'
    smoke('adb-state rc=93')
    # Tampered add-on helper rejection before even the no-device stub.
    altered=out/'R14Awake'/'LocalCodec2.ps1';altered.write_bytes(altered.read_bytes()+b'\n')
    smoke('Wrong exact size or SHA256')
    assert not list((out/'VenusLogs').glob('boot-*.gate-attempted'))
    print('PASS_HOST_ENTRY: actual entry validated R13 release-kit, images, candidate and helper pins then stopped on mock adb get-state=93; tamper rejected before adb; no gate marker; deterministic generator.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('zip',type=Path);p.add_argument('evidence',type=Path);p.add_argument('pwsh',type=Path)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='r14-venus-host-',dir=Path(__file__).parent) as d:test(a.zip,a.evidence,a.pwsh,Path(d))
