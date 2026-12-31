#!/usr/bin/env python3
"""Static F25/Android interoperability and IPA integrity gates, not a device test."""
import sys,re,subprocess,hashlib,pathlib,tempfile
V=pathlib.Path(sys.argv[1]); old=V/'lib64/libcamera.so'; new=pathlib.Path(sys.argv[2]); pem=pathlib.Path(sys.argv[3]); der=pathlib.Path(sys.argv[4]).read_bytes()
def elf(*a): return subprocess.check_output(['readelf',*map(str,a)],text=True)
def dyn(path):
    text=elf('-dW',path); get=lambda n:re.findall(r'\('+n+r'\).*?\[([^\]]*)\]',text)
    assert not get('RPATH') and not get('RUNPATH'),path
    return get('SONAME'),get('NEEDED')
def syms(path):
    d,u=set(),set()
    for line in elf('--dyn-syms','--wide',path).splitlines():
        c=line.split()
        if len(c)>=8 and c[0].endswith(':') and c[4] in ('GLOBAL','WEAK') and c[5] in ('DEFAULT','PROTECTED'):
            (u if c[6]=='UND' else d).add(c[7])
    return d,u
assert 'AArch64' in elf('-h',new) and 'ELF64' in elf('-h',new)
assert dyn(old)==dyn(new); print('ARM64; identical SONAME/NEEDED; no RPATH/RUNPATH:',*dyn(new))
d0,u0=syms(old);d1,u1=syms(new)
print('exports old/new/removed/added',*(len(x) for x in (d0,d1,d0-d1,d1-d0)))
print('imports old/new/removed/added',*(len(x) for x in (u0,u1,u0-u1,u1-u0)))
if d0-d1: print('removed exports', sorted(d0-d1))
if u1-u0: print('new imports',sorted(u1-u0))
assert not (d0-d1) and not (u1-u0)
for rel in ('lib64/hw/camera.msmnile.so','lib64/libcamera/ipa/ipa_soft_simple.so','lib64/libcamera-base.so','lib64/libflame_mapper5.so','lib64/libflame_camera_metadata.so','bin/hw/android.hardware.camera.provider@2.4-service_64'):
    x=V/rel; d,u=syms(x); req=u&d0
    assert not(req-d1)
    print(rel,len(req),'required libcamera symbols preserved; retained SHA256',hashlib.sha256(x.read_bytes()).hexdigest())
assert old.read_bytes().count(der)==1 and new.read_bytes().count(der)==1
ipa=V/'lib64/libcamera/ipa/ipa_soft_simple.so'; cmd=['openssl','dgst','-sha256','-verify',str(pem),'-signature',str(ipa)+'.sign']
subprocess.run(cmd+[str(ipa)],check=True)
with tempfile.NamedTemporaryFile() as f:
    data=bytearray(ipa.read_bytes()); data[-1]^=1;f.write(data);f.flush()
    assert subprocess.run(cmd+[f.name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0
print('F25 IPA unmodified positive/tampered copy negative; embedded public-key bytes match')
print('new libcamera.so SHA256',hashlib.sha256(new.read_bytes()).hexdigest())
