#!/usr/bin/env python3
"""Read-only final camera ELF/staged IPA proof; no writes or loading binaries."""
import argparse,pathlib,hashlib,subprocess,re
P=pathlib.Path
def run(*a):return subprocess.check_output([str(x) for x in a],text=True,stderr=subprocess.STDOUT)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def syms(nm,path,undef=False):
    r=run(nm,'--dynamic','--undefined-only' if undef else '--defined-only','--format=posix',path)
    return {line.split()[0].split('@')[0] for line in r.splitlines() if len(line.split())>=2}
def main():
    a=argparse.ArgumentParser()
    a.add_argument('stage',type=P,help='final meson DESTDIR, containing vendor/')
    a.add_argument('--pub-der',required=True,type=P,help='exact generated public key DER; never private')
    a.add_argument('--pub-pem',required=True,type=P)
    a.add_argument('--extra-elf',action='append',type=P,default=[])
    a.add_argument('--nm',type=P)
    a.add_argument('--ndk-runtime',type=P)
    a.add_argument('--existing-runtime',type=P)
    a=a.parse_args()
    v=a.stage/'vendor'; l=v/'lib64'
    camera=l/'hw/camera.msmnile.so'
    if not camera.is_file():camera=l/'libcamera-hal.so'
    ipa=l/'libcamera/ipa/ipa_soft_simple.so'
    libcam=l/'libcamera.so'
    tune=v/'etc/libcamera/ipa/simple/uncalibrated.yaml'
    if not tune.is_file():tune=v/'share/libcamera/ipa/simple/uncalibrated.yaml'
    libraries=[camera,libcam,l/'libcamera-base.so',ipa]
    worker=v/'libexec/libcamera/soft_ipa_proxy'
    if worker.exists():libraries.append(worker)
    libraries+=a.extra_elf
    for p in libraries+[P(str(ipa)+'.sign'),tune]:
        assert p.is_file() and not p.is_symlink(),p
        print('SHA256',sha(p),p.name)
    for p in libraries:
        h=run('readelf','-h',p)
        assert re.search(r'Machine:\s*AArch64',h)
        d=run('readelf','-d',p)
        r=re.findall(r'\((?:RUNPATH|RPATH)\).*\[(.*)\]',d)
        for value in r:
            for token in value.split(':'):
                assert token.startswith('$ORIGIN') and not ('/tmp/' in token or '/workspace/' in token), (p,value)
        print('ELF',p.name,'RPATH='+(';'.join(r) if r else 'none'))
    der=a.pub_der.read_bytes()
    converted=subprocess.check_output(['openssl','pkey','-pubin','-in',str(a.pub_pem),'-outform','DER'])
    assert der==converted
    assert der in libcam.read_bytes(), 'installed libcamera does not embed supplied key'
    proof=run('openssl','dgst','-sha256','-verify',a.pub_pem,'-signature',P(str(ipa)+'.sign'),ipa)
    assert 'Verified OK' in proof
    print('IPA installed signature Verified OK; exact public key embedded',hashlib.sha256(der).hexdigest())
    if a.nm or a.ndk_runtime or a.existing_runtime:
        assert a.nm and a.ndk_runtime and a.existing_runtime
        new=syms(a.nm,a.ndk_runtime); existing=syms(a.nm,a.existing_runtime)
        union=set()
        for p in libraries:
            req=syms(a.nm,p,True)&new
            union|=req
            assert req<=existing,(p,req-existing)
            print('NDK runtime',p.name,'required',len(req),'missing',len(req-existing))
        print('Existing runtime SHA',sha(a.existing_runtime),'required union',len(union),'missing',len(union-existing))
    print('Final stage static checks PASS; no device test or policy modification.')
if __name__=='__main__':main()
