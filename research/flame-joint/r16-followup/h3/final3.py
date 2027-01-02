from pathlib import Path as P
import json,hashlib,subprocess,zipfile,shutil
def sha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
kit=P("h3kit/Flame-R16C2")
a,b=[json.load(open(p+'/build-receipt.json')) for p in ['new/out','dep/out']]
assert a['compiler']==b['compiler']
assert all(sha(P("dep/out")/n)==h for n,h in b['objects'].items())
changed=sorted(x for x,h in a['objects'].items() if b['objects'][x]!=h)
assert changed==sorted(['PublicService.o','FlameEncoderFactory.o','FlameEncoderEvidence.o','PublicEvidenceLock.o'])
name='android.hardware.media.c2-default-service'
assert a['outputs'][name]['needed']==b['outputs'][name]['needed']
svc=P('dep/out')/name
assert sha(svc)==b['outputs'][name]['sha256']
assert svc.read_bytes()[16:20]==bytes([3,0,183,0])
symbols=subprocess.check_output(['readelf','-Ws','--demangle',svc],text=True)
for fn in ['appendNativeQualifiedPrivateEncoders','createQualificationEncoderFactory','Bridge::openExact','V4L2ComponentFactory::create','ComponentStore::Builder::encoder','ComponentStore::Builder::decoder','copyGraphicToNv12']:
 assert any(' FUNC ' in l and ' UND ' not in l and fn+'(' in l for l in symbols.splitlines()),fn
assert b'sys.boot_completed' not in svc.read_bytes()
for t in json.load(open('receipts.json'))['tuples']:assert t['name'].encode() in svc.read_bytes()
assert sha(kit/'modules/venus-enc.ko').encode() in svc.read_bytes()
assert sha('native.json').encode() in svc.read_bytes()
manifest=json.load(open(kit/'candidate-lock.json'))
for p,h in manifest['files'].items():assert sha(kit/p)==h
assert sha(next(kit.glob('*H3.img')))==sha('h3.img')
for p in ['C2-OFFLINE-AUDIT.json','btf-all-result.json','peer-kmi-all.json']:(kit/'evidence'/p).rename(kit/'evidence'/('BASELINE-ONLY-'+p))
report=dict(compiler=b['compiler'],service=b['outputs'][name],changed_objects=changed,modules={p:h for p,h in manifest['files'].items() if p.endswith('.ko')},crc_matches=487,airbrush_mock_cases=28,app_encoding_verified=False,boot_verified=False,airbrush_hardware_verified=False,qualification_only=True,vendor_sha256=sha('h3.img'))
(kit/'evidence/H3.json').write_text(json.dumps(report,indent=2)+'\n')
paths=[p for p in sorted(kit.rglob('*')) if p.is_file() and p!=kit/'SHA256SUMS' and 'H3.img' not in p.name]
(kit/'SHA256SUMS').write_text(''.join(sha(f)+'  '+f.relative_to(kit).as_posix()+'\n' for f in paths))
out=P('/mnt/data/Flame-R16C2-H3.zip')
with zipfile.ZipFile(out,'w',8) as z:
 for p in paths+[kit/'SHA256SUMS']:z.write(p,p.relative_to(kit.parent).as_posix())
with zipfile.ZipFile(out) as z:
 assert not z.testzip()
 for p in paths:assert hashlib.sha256(z.read(p.relative_to(kit.parent).as_posix())).hexdigest()==sha(p)
 print(len(paths),out.stat().st_size,sha(out))
