#!/usr/bin/env python3
"""Synthetic ARM64 metadata/CPIO/boot fixtures. No actual experimental Image or kit."""
import gzip
import json
import struct
import tempfile
from pathlib import Path
import repack as r

OLD="6.18.39-fake-f25-r7"
NEW="6.18.39-fake-f25-venus-research"
CRC=0x12345678
CORECFG=b'''# CONFIG_VIDEO_QCOM_VENUS is not set
# CONFIG_VIDEO_QCOM_IRIS is not set
# CONFIG_OF_OVERLAY is not set
CONFIG_MODVERSIONS=y
CONFIG_DEBUG_INFO_BTF_MODULES=y
CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y
'''
NEWCFG=CORECFG.replace(b"# CONFIG_VIDEO_QCOM_VENUS is not set",b"CONFIG_VIDEO_QCOM_VENUS=m\nCONFIG_OF_DYNAMIC=y")

def fake_elf(name, release, crc=CRC, dep="", btf=True):
    data={
        b".modinfo":(f"name={name[:-3].replace('-','_')}\0vermagic={release} {r.MAGIC_TAIL}\0depends={dep}\0").encode(),
        b"__versions":struct.pack("<Q56s",crc,b"module_layout"),
        b".BTF":b"\x9f\xeb\x01\x00"+b"fixture",
        b".BTF.base":b"\x9f\xeb\x01\x00"+b"fixture",
    }
    if not btf: del data[b".BTF.base"]
    names=b"\0.shstrtab\0"
    for k in data:names+=k+b"\0"
    contents={b".shstrtab":names,**data}; section_rows=[bytes(64)]; buf=bytearray(64)
    for k,v in contents.items():
        off=len(buf); buf.extend(v)
        section_rows.append(struct.pack("<IIQQQQIIQQ",names.index(k),3 if k==b".shstrtab" else 1,0,0,off,len(v),0,0,1,0))
    buf.extend(bytes((-len(buf))%8)); shoff=len(buf)
    buf.extend(b"".join(section_rows))
    ident=b"\x7fELF\x02\x01\x01"+bytes(9)
    h=struct.pack("<16sHHIQQQIHHHHHH",ident,1,183,1,0,0,shoff,0,64,0,0,64,len(section_rows),1)
    buf[:64]=h
    return bytes(buf)

def record(name,body,idx=1):
    n=name.encode()+b"\0"; fields=[idx,0o100644,0,0,1,0,len(body),0,0,0,0,len(n),0]
    head=b"070701"+b"".join(f"{x:08x}".encode() for x in fields)
    prefix=head+n; prefix+=bytes((-len(prefix))%4)
    return prefix+body+bytes((-len(body))%4)
def cpio(rows):
    z=b"".join(record(n,b,i+1) for i,(n,b) in enumerate(rows))
    return z+bytes((-len(z))%512)
def fake_image(release):
    b=bytearray(256);b[56:60]=b"ARMd"; data=b"Linux version "+release.encode()+b" (fictional) "
    b[64:64+len(data)]=data
    return bytes(b)
def boot_header():
    h=bytearray(4096);h[:8]=b"ANDROID!"
    for off,value in [(36,4096),(40,2),(1644,1660),(12,0x10008000),(20,0x11000000)]:
        struct.pack_into("<I",h,off,value)
    struct.pack_into("<Q",h,1652,0x11f00000)
    flag=b"androidboot.flame_sensor_registry=1 console=tty0"
    h[64:64+len(flag)]=flag
    h[608:618]=b"EXTRA-ARGS"
    return h

def fixture(w):
    basekit=w/"base";basekit.mkdir()
    out=w/"out";(out/"arch/arm64/boot").mkdir(parents=True);(out/"include/config").mkdir(parents=True)
    ext=w/"early";ext.mkdir()
    basecfg=w/"old.config";basecfg.write_bytes(CORECFG)
    (out/".config").write_bytes(NEWCFG)
    (out/"Module.symvers").write_text(f"0x{CRC:08x}\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\n")
    (out/"include/config/kernel.release").write_text(NEW+"\n")
    olddt=b"fictional old DT bytes";newdt=w/"direct.dtb";newdt.write_bytes(b"fictional direct disabled DT bytes")
    kernel=gzip.compress(fake_image(OLD),mtime=0)
    data=[]
    for name in r.RECORDS:
        b=fake_elf(Path(name).name,OLD) if name.endswith(".ko") else b""
        if name in ("init","mount-android","ramcfg.ext4"):b=(name+":immutable").encode()
        data.append((name,b))
    rd=gzip.compress(cpio(data),mtime=0)
    loader=b"fictional loader (non executable)"
    ram=r.compose(boot_header(),[kernel,rd,b"",b"",olddt])
    (basekit/"1-loader.img").write_bytes(loader);(basekit/"2-ram.img").write_bytes(ram)
    (basekit/"SHA256SUMS").write_text(f"{r.sha(loader)}  1-loader.img\n{r.sha(ram)}  2-ram.img\n")
    pol=r.Policy(r.sha(loader),r.sha(ram),r.sha(kernel),r.sha(rd),r.sha(olddt),r.sha(CORECFG),r.sha(newdt.read_bytes()),OLD)
    img=fake_image(NEW); (out/"arch/arm64/boot/Image").write_bytes(img)
    (out/"arch/arm64/boot/Image.gz").write_bytes(gzip.compress(img,mtime=0))
    for n in r.EARLY:(ext/n).write_bytes(fake_elf(n,NEW))
    return pol,basekit,basecfg,out,ext,newdt

def rejects(label,f):
    try:f()
    except r.Reject: print("PASS rejects:",label)
    else:raise AssertionError("accepted "+label)

def with_file_mutation(path,content,check,label):
    old=path.read_bytes();path.write_bytes(content)
    try:rejects(label,check)
    finally:path.write_bytes(old)

with tempfile.TemporaryDirectory(prefix="mock-repack-",dir=Path(__file__).parent) as tmp:
    w=Path(tmp); pol,basekit,basecfg,out,ext,dt=fixture(w)
    b=r.load_base(basekit,basecfg,pol)
    inspect=lambda:r.inspect_inputs(b,out,ext,dt,pol)
    i=inspect();r.validate_lock(i.lock,i)
    result,report=r.compose_verified(b,i)
    assert report["updated_early_modules"]==8 and report["unchanged_nonmodule_cpio_records"]==9
    assert report["unchanged_cmdline"] and report["no_venus_autoload"]
    h,p,_=r.parse_boot(result);assert h[1648:1652]==struct.pack("<I",len(i.dtb))
    # Output only fake kit within TemporaryDirectory, immediately removed.
    kit=w/"synthetic-kit"
    r.write_kit(kit,b,i)
    assert (kit/"2-ram.img").read_bytes()==result
    r.verify_pair(b,i,(kit/"2-ram.img").read_bytes(),(kit/"1-loader.img").read_bytes())
    print("PASS synthetic exact round-trip / 8 early KOs / 9 immutable CPIO records / pinned DTB / boot header v2 ID")
    rejects("existing kit destination",lambda:r.write_kit(kit,b,i))
    checkbase=lambda:r.load_base(basekit,basecfg,pol)
    with_file_mutation(basekit/"1-loader.img",b"other",checkbase,"wrong base loader")
    with_file_mutation(basekit/"2-ram.img",b"other",checkbase,"wrong base RAM")
    with_file_mutation(basekit/"SHA256SUMS",b"",checkbase,"bad R7 checksum manifest")
    with_file_mutation(basecfg,b"invalid",checkbase,"wrong R7 config")
    with_file_mutation(dt,b"wrong DT",inspect,"wrong direct DT or old DT")
    n=sorted(r.EARLY)[0]; f=ext/n
    with_file_mutation(f,fake_elf(n,OLD),inspect,"stale R7 KO")
    with_file_mutation(f,fake_elf(n,NEW,crc=CRC+1),inspect,"mismatched module CRC")
    with_file_mutation(f,b"malformed module",inspect,"corrupt KO")
    with_file_mutation(f,fake_elf(n,NEW,dep="venus_core"),inspect,"new early module dependency")
    with_file_mutation(f,fake_elf(n,NEW,btf=False),inspect,"missing BTF.base")
    bad=ext/"flame_venus_gate.ko";bad.write_bytes(fake_elf("flame_venus_gate.ko",NEW))
    rejects("extra early gate/auto-load",inspect);bad.unlink()
    wrong=ext/"venus-core.ko";wrong.write_bytes(fake_elf("venus-core.ko",NEW))
    rejects("extra Venus core auto-load",inspect);wrong.unlink()
    with_file_mutation(out/"arch/arm64/boot/Image.gz",b"notgzip",inspect,"damaged Image.gz")
    with_file_mutation(out/".config",NEWCFG.replace(b"CONFIG_VIDEO_QCOM_VENUS=m",b"CONFIG_VIDEO_QCOM_VENUS=y"),inspect,"Venus built in")
    with_file_mutation(out/".config",NEWCFG.replace(b"CONFIG_OF_DYNAMIC=y",b""),inspect,"OF_DYNAMIC absent")
    with_file_mutation(out/".config",NEWCFG.replace(b"# CONFIG_OF_OVERLAY is not set",b"CONFIG_OF_OVERLAY=y"),inspect,"unexpected OF_OVERLAY")
    with_file_mutation(out/".config",NEWCFG.replace(b"CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y",b"# CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT is not set"),inspect,"global SMMU policy changed")
    rejects("different lock hash",lambda:r.validate_lock({**i.lock,"image_sha256":"0"*64},i))
    rejects("duplicate lock key",lambda:r.strict_json(b'{"release":1,"release":2}'))
    mutate=lambda raw,off:raw[:off]+bytes([raw[off]^1])+raw[off+1:]
    rejects("bad image boot ID",lambda:r.verify_pair(b,i,mutate(result,576),b.loader))
    rejects("nonzero boot padding",lambda:r.verify_pair(b,i,mutate(result,r.PAGE+len(i.image_gz)),b.loader))
    rejects("immutable cmdline byte",lambda:r.verify_pair(b,i,mutate(result,610),b.loader))
    rejects("changed loader after pack",lambda:r.verify_pair(b,i,result,b.loader+b"x"))
    # Recompute valid outer ID/padding around malicious CPIO; validator must still refuse.
    rows=[(rec.name,rec.body) for rec in r.walk_cpio(r.unpack_gzip(p[1]))]
    def with_cpio(rows):
        return r.compose(h,[p[0],gzip.compress(cpio(rows),mtime=0),p[2],p[3],p[4]])
    altered=[(name,body+b"x" if name=="init" else body) for name,body in rows]
    rejects("changed nonmodule init content with fresh boot ID",lambda:r.verify_pair(b,i,with_cpio(altered),b.loader))
    altered=rows[:-1]+[("drivers/venus-core.ko",fake_elf("venus-core.ko",NEW))]+rows[-1:]
    rejects("auto-loaded Venus in candidate CPIO with valid boot ID",lambda:r.verify_pair(b,i,with_cpio(altered),b.loader))
    altered=[(name,body+b"x" if name=="drivers/"+n else body) for name,body in rows]
    rejects("changed early module content with fresh boot ID",lambda:r.verify_pair(b,i,with_cpio(altered),b.loader))
    rejects("candidate wrong DT with valid boot ID",lambda:r.verify_pair(b,i,r.compose(h,[p[0],p[1],p[2],p[3],b"wrong"]),b.loader))
print("All synthetic negative tests passed. No actual candidate Image, bootable kit, phone or partition operation.")
