#!/usr/bin/env python3
"""Pair the reviewed R13-specific local AVC decoder and A3 camera on unmodified R11."""
import argparse,hashlib,json,re,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'f25-r13-inputs'))
from assemble_paced import resolve_tools,verify_payloads,hs
from block_delta import BLOCK,records,req,emit
from recover_inputs import R11,SIZE,publish_dir
from joint_pins import ELF,ELF_BYTES,KERNEL,OLD_R12,PROOF,CAMERA,CAMERA_BYTES

def check_binary_pin():
    req(isinstance(ELF,str) and re.fullmatch('[0-9a-f]{64}',ELF) and ELF!=OLD_R12 and type(ELF_BYTES) is int and 0<ELF_BYTES<8*1024*1024,'R13 cross-reviewed component pin not finalized')

def checked_probe(A,m,elf,base,entries):
    check_binary_pin(); elf=A.local_file(elf);b=elf.read_bytes()
    req(len(b)==ELF_BYTES and hashlib.sha256(b).hexdigest()==ELF,'not the R13 paired C2 ELF')
    req(b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',b,16)==(3,183),'expected AArch64 PIE')
    req(KERNEL.encode()+b'\0' in b and PROOF.encode()+b'\0' in b,'wrong kernel or proof gate')
    req(b'f25-r12-ssc-venus' not in b and b'flame-r12-native-c2.proof' not in b,'old R12 gate remained')
    text=subprocess.check_output(['readelf','-W','-d','-l','-n',str(elf)],text=True)
    deps=m['dependency_sha256'];needed=re.findall(r'Shared library: \[([^\]]+)\]',text)
    req(needed==m['needed'] and len(needed)==len(set(needed)) and 'Requesting program interpreter: /system/bin/linker64' in text and 'Build ID: ' not in text,'different Android linker/ABI')
    req('BIND_NOW' in text and 'PIE' in text and 'GNU_RELRO' in text and re.search(r'GNU_STACK.* RW\s',text) and not re.search(r'LOAD.* RWE\s|\((RPATH|RUNPATH)\)',text),'ELF hardening regression')
    req(set(deps)=={n for n in needed if '/lib64/'+n in entries} and set(needed)-set(deps)=={'liblog.so','libm.so','libc.so'},'unexpected vendor or platform DSO')
    for name,want in deps.items():req(A.h(A.cat(base,'/lib64/'+name))==want,'incorrect R11 dependency '+name)
    return b

def checked_camera(A,repository,base,inv,path):
    # Distinct canonical new R13 core. Keep the R12 donor manifest pinned only for
    # original R11 path/meta/consumer/dependency information, NOT as the new payload.
    from importlib import util
    folder=repository/'research/flame-camera/f25-r12-combined-vendor';meta=folder/'manifest.json';src=folder/'assemble.py'
    req(hs(src)=='e55bfd61de2c5909839e278a6e114cb9bda182f5d7ddf172bd1247ee195b179a' and hs(meta)=='fa272d159be1e25fe61366eb77fc33229472211868bacfe929ab668af344e802','unexpected reviewed camera donor')
    spec=util.spec_from_file_location('r13_camera_donor',src); C=util.module_from_spec(spec);spec.loader.exec_module(C)
    m=json.loads(meta.read_bytes(),object_pairs_hook=A.no_duplicate_object)
    req(A.stmeta(inv[3][C.PATH])[:9]==('3285','regular','0644','0x80000','0','0','0',str(C.OLD_SIZE),'1') and A.attrs(inv[3][C.PATH])=={'security.selinux':'26'} and inv[4][C.PATH+' security.selinux']==C.LABEL and inv[6][C.PATH]==tuple(range(132621,132960)) and A.h(A.cat(base,C.PATH))==C.OLD,'incorrect original R11 camera inode or old data')
    path=A.local_file(path);b=path.read_bytes()
    req(len(b)==CAMERA_BYTES and A.h(b)==CAMERA and b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',b,16)==(3,183),'incorrect canonical R13 camera core')
    out=subprocess.check_output(['readelf','-W','-d','-l',str(path)],text=True)
    need=re.findall(r'Shared library: \[([^\]]+)\]',out)
    req(need==m['needed']==C.NEEDED and re.findall(r'Library soname: \[([^\]]+)\]',out)==['libcamera.so'],'exact DSO needed/soname')
    req('BIND_NOW' in out and 'GNU_RELRO' in out and re.search(r'GNU_STACK.* RW\s',out) and not re.search(r'LOAD.* RWE\s|\((RPATH|RUNPATH)\)',out),'DSO hardening')
    deps=m['dependency_sha256'];cons=m['consumer_sha256']
    req(set(deps)=={n for n in need if '/lib64/'+n in inv[1]} and set(need)-set(deps)=={'libdl.so','libc.so'},'camera vendor dependencies')
    for n,want in deps.items():req(A.h(A.cat(base,'/lib64/'+n))==want,'old camera dependency '+n)
    for n,want in cons.items():req(n in inv[1] and A.h(A.cat(base,n))==want,'changed original camera consumer/IPA '+n)
    return C.PATH,b

def run(a):
    check_binary_pin();A,B,m=resolve_tools(a.repository);base=A.local_file(a.r11);inv=B.audit_base(A,base)
    payloads={B.PATH:checked_probe(A,m,a.probe,base,inv[1])}
    camera,data=checked_camera(A,a.repository,base,inv,a.camera);payloads[camera]=data
    if not a.output:return
    final=a.output;req(final.parent.is_dir() and not final.exists() and not final.is_symlink(),'new output directory required')
    req(shutil.disk_usage(final.parent).free>SIZE+128*1024*1024,'insufficient private assembly space')
    with tempfile.TemporaryDirectory(dir=final.parent) as w:
        bundle=Path(w)/'bundle';bundle.mkdir(mode=0o700);audit=bundle/'audit';audit.mkdir()
        dest=bundle/'vendor-local-paced.img';count=A.count_nonzero(base);req(A.clone_sparse(base,dest,SIZE,R11)==count,'clone mismatch')
        _,_,paths,stats,ea,mapped,maps=inv;A.install_existing(dest,payloads,stats,maps,paths,ea,mapped,audit)
        protected,summary=verify_payloads(A,B,base,dest,inv,payloads);expected=hs(dest)
        req(a.expected is None or expected==a.expected,'output differs from reviewed original')
        with base.open('rb') as f,dest.open('rb') as g:r=emit(f,g,SIZE,R11,expected,bundle)
        blocks=[]
        for name in ('forward.delta.bin','inverse.delta.bin'):
            with (bundle/name).open('rb') as f:changed={off//BLOCK for off,_ in records(f,SIZE)}
            req(not changed&protected,'protected R11 data blocks changed');blocks.append(changed)
        req(blocks[0]==blocks[1] and hs(base)==R11,'input/transport changed')
        r.update(summary);r.update(status='OFFLINE_R13_LOCAL_PACED_C2_PLUS_AGC',component_sha256=ELF,kernel_release_required=KERNEL,native_receipt_path=PROOF,modified_payloads={k:A.h(v) for k,v in payloads.items()},public_codec2_registered=False,camera_unchanged_from_r11=False,device_tested=False)
        (bundle/'receipt.json').write_text(json.dumps(r,indent=2,sort_keys=True)+'\n');publish_dir(bundle,final)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('repository','r11','probe','camera'):p.add_argument(n,type=Path)
    p.add_argument('--output',type=Path,help='absent: read-only preflight, never writes image')
    p.add_argument('--expected');run(p.parse_args())
