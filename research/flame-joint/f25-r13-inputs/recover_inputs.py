#!/usr/bin/env python3
"""Extract only digest-pinned local ELF inputs from an exact R11 vendor. No mount, phone or writes to the source."""
import argparse, ctypes, hashlib, json, os, stat, struct, tempfile
from pathlib import Path

R11 = "de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419"
OLD_ELF = "037085f4bd9ba9de8249b8c6e9093a8242c8015010a060e611ebe200146ffe33"
PINS_SHA = "a19cec2e89651eb96bb5df4bf9fb43df61333016"  # Git blob for the exact target pin file.
SIZE = 941215744

def ck(ok, what):
    if not ok:
        raise ValueError(what)
def publish_dir(src,dest):
    """Atomic no-clobber publication on Linux, including an existing empty dir/symlink."""
    libc=ctypes.CDLL(None,use_errno=True)
    rename=getattr(libc,'renameat2',None)
    ck(rename is not None,'renameat2 required for no-clobber publication')
    rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    rename.restype=ctypes.c_int
    if rename(-100,os.fsencode(src),-100,os.fsencode(dest),1):
        err=ctypes.get_errno();raise OSError(err,os.strerror(err),str(dest))
def u16(buf, i):
    return struct.unpack_from("<H",buf,i)[0]
def u32(buf, i):
    return struct.unpack_from("<I",buf,i)[0]
class R11Image:
    """Read-only decoder limited to this exact little-endian ext4 image geometry."""
    def __init__(self, f):
        self.f=f
        self.length=f.seek(0,2)
        ck(self.length == SIZE, "not the exact R11 raw image size")
        f.seek(0)
        ck(hashlib.file_digest(f,"sha256").hexdigest() == R11, "not the exact R11 raw digest")
        s=self.get(1024,1024)
        ck((u16(s,56), u32(s,24),u32(s,96),u16(s,88),u32(s,40),u32(s,4)) == (0xef53,2,0x42,256,416,SIZE//4096), "unexpected ext4 geometry")
    def get(self,off,n):
        ck(0<=off<=self.length and 0<=n<=self.length-off,"range outside image")
        self.f.seek(off); data=self.f.read(n); ck(len(data)==n,"short image read")
        return data
    def ino(self,index):
        ck(index>0,"invalid inode")
        group,slot=divmod(index-1,416)
        gd=self.get(4096+32*group,32)
        return self.get(4096*u32(gd,8)+slot*256,256)
    def extents(self,tree,expect=None):
        magic,count,mx,depth=struct.unpack_from("<4H",tree)
        ck(magic==0xf30a and count<=mx and 12+12*count<=len(tree) and depth<=5 and (expect is None or depth==expect),"bad extent tree")
        for i in range(count):
            off=12*(i+1); logical=u32(tree,off)
            if depth:
                b=u32(tree,off+4)+(u16(tree,off+8)<<32)
                yield from self.extents(self.get(b*4096,4096),depth-1)
            else:
                count=u16(tree,off+4); ck(0<count<=32768,"unwritten extents not supported")
                b=u32(tree,off+8)+(u16(tree,off+6)<<32)
                yield logical,b,count
    def content(self,ino):
        d=self.ino(ino); size=u32(d,4)+(u32(d,108)<<32)
        ck(size<64*1024*1024 and u32(d,32)&0x80000,"oversized or non-extent inode")
        ret=bytearray(size); end=0
        for l,b,n in self.extents(d[40:100]):
            begin=4096*l; ck(end<=begin<size,"bad logical extent"); end=min(size,begin+4096*n)
            ret[begin:end]=self.get(4096*b,end-begin)
        return bytes(ret)
    def entries(self,ino):
        ck(stat.S_ISDIR(u16(self.ino(ino),0)),"not directory")
        data=self.content(ino)
        for page in range(0,len(data),4096):
            i=page
            while i<min(page+4096,len(data)):
                child,recl,n,ftype=struct.unpack_from("<IHBB",data,i)
                ck(recl>=8 and recl%4==0 and recl<=min(4096+page,len(data))-i and n<=recl-8,"invalid directory record")
                name=data[i+8:i+8+n]
                if child and name not in (b".",b".."):
                    yield name.decode("utf-8"),child,ftype
                i+=recl
    def locate(self,path):
        ino=2
        for s in path.split("/"):
            refs=[child for name,child,_ in self.entries(ino) if s==name]
            if not refs:
                return None
            ck(len(refs)==1,"duplicate component"); ino=refs[0]
        ck(stat.S_ISREG(u16(self.ino(ino),0)),"not regular inode")
        return ino

def recover(raw,pins,dest):
    b=pins.read_bytes(); ck(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==PINS_SHA,"target pins do not match reviewed Git object")
    ck(hashlib.sha256(b).hexdigest()=="680c6f2ee01a2df5699271c28e84574a94834ada79303dbe960c4dc843c37679","target pins SHA-256 changed")
    p=json.loads(b); entries={"lib64/"+name:sha for name,sha in p["vendor_direct_link_inputs_sha256"].items()}
    ck(len(entries)==11,"expected eleven pinned libraries")
    entries["bin/flame_c2_probe"]=OLD_ELF
    ck(not dest.exists() and dest.parent.is_dir(),"choose a fresh destination with existing parent")
    report={"image_sha256":R11,"files":{},"system_liblog_from_vendor":False}
    with raw.open("rb") as f, tempfile.TemporaryDirectory(dir=dest.parent) as w:
        fs=R11Image(f); stage=Path(w)/"verified"; stage.mkdir()
        for path,want in sorted(entries.items()):
            ino=fs.locate(path); ck(ino is not None,f"missing {path}")
            data=fs.content(ino)
            ck(data[:6]==b"\x7fELF\x02\x01" and u16(data,18)==183 and hashlib.sha256(data).hexdigest()==want,f"incompatible ELF {path}")
            out=stage/path; out.parent.mkdir(exist_ok=True); out.write_bytes(data)
            report["files"][path]={"inode":ino,"bytes":len(data),"sha256":want}
        (stage/"receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        publish_dir(stage,dest)
    print(f"verified {len(entries)-1} arm64 vendor libraries plus old R11 probe; no system library synthesized")
if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("raw",type=Path);a.add_argument("pins",type=Path);a.add_argument("new_dest",type=Path);v=a.parse_args();recover(v.raw,v.pins,v.new_dest)
