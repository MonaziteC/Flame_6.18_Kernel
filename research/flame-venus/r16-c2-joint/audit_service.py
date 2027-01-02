"""Validate the linked qualifier against the real passive decoder receipt. Offline only."""
import hashlib,json,re,subprocess,sys
from pathlib import Path

def require(ok,why):
    if not ok:raise ValueError(why)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def audit(old,new):
    name='android.hardware.media.c2-default-service'
    so=new/name
    a,b=[json.loads((folder/'build-receipt.json').read_text()) for folder in (old,new)]
    for folder,doc in [(old,a),(new,b)]:
        require(sha(folder/name)==doc['outputs'][name]['sha256'],'service hash')
    require(a['compiler']==b['compiler'] and '14054843,' in b['compiler'],'compiler')
    require(a['evidence_lock_sha256']==b['evidence_lock_sha256'],'decoder lock')
    before,after=a['objects'],b['objects']
    added={'FlameEncoderBridge.o','FlameEncoderFactory.o','FlameEncoderEvidence.o','EncoderStoreIntegration.o'}
    require(set(after)==set(before)|added,'translation units')
    for k,h in after.items():
        require(Path(k).name==k and sha(new/k)==h,'object '+k)
    changed={k for k,h in before.items() if h!=after[k]}
    require(changed=={'PublicService.o'},'changed decoder objects '+repr(changed))
    require(so.read_bytes()[:6]==b'\x7fELF\x02\x01' and so.read_bytes()[16:20]==bytes([3,0,183,0]),'ELF')
    dyn=subprocess.check_output(['readelf','-Wd',so],text=True)
    libs=re.findall(r'\(NEEDED\).*?\[(.*?)\]',dyn)
    require(libs==a['outputs'][name]['needed']==b['outputs'][name]['needed'],'DT_NEEDED')
    funcs=('appendNativeQualifiedPrivateEncoders','createQualificationEncoderFactory',
           'Bridge::openExact','V4L2ComponentFactory::create','ComponentStore::Builder::encoder',
           'ComponentStore::Builder::decoder','copyGraphicToNv12')
    symbols=subprocess.check_output(['readelf','-Ws','--demangle',so],text=True)
    for fn in funcs:
        require(any(' FUNC ' in l and ' UND ' not in l and fn+'(' in l for l in symbols.splitlines()),fn)
    return dict(sha256=sha(so),size=so.stat().st_size,objects=len(after),
                unchanged=len(before)-len(changed),added=sorted(added),defined=list(funcs),
                needed=libs,registration_tested=False,hardware_tested=False)
if __name__=='__main__':
    print(json.dumps(audit(*map(Path,sys.argv[1:])),indent=2))
