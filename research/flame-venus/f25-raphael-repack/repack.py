#!/usr/bin/env python3
"""Flame Venus research-only RAM boot image repack, no partition operations.
Production inputs are pinned to the actual R7 template and direct disabled DT.
Requires independently reviewed lock JSON from a matched experimental build.
"""
import argparse
import gzip
import hashlib
import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path

PAGE = 4096
MAX_BOOT = 64 * 1024**2
MAX_RAW = 128 * 1024**2
FIELDS = (8, 16, 24, 1632, 1648)
MUTABLE = set(range(8,12)) | set(range(16,20)) | set(range(1648,1652)) | set(range(576,596))
EARLY = frozenset("boot_watch.ko flamelog.ko ftm5.ko i2c-qcom-geni.ko max1720x_battery.ko pm8941-pwrkey.ko qcom_tsens.ko rtc-pm8xxx.ko".split())
# Exact names, order, and data of every other CPIO record are retained.
RECORDS = (".","dev","drivers",*(f"drivers/{x}" for x in sorted(EARLY)),
           "init","mount-android","proc","ramcfg.ext4","sys","TRAILER!!!")
STABLE_RELEASE = "6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7"
MAGIC_TAIL = "SMP preempt mod_unload modversions aarch64"

class Reject(ValueError):
    pass
def need(ok, why):
    if not ok:
        raise Reject(why)
def sha(b):
    return hashlib.sha256(b).hexdigest()
def align(n, a=PAGE):
    return (n+a-1)//a*a
def locked_digest(text):
    return isinstance(text,str) and re.fullmatch(r"[0-9a-f]{64}",text) is not None
def read(p, limit=MAX_BOOT):
    p=Path(p)
    need(p.is_file() and not p.is_symlink(), f"not a regular file: {p}")
    need(p.stat().st_size <= limit, f"file too large: {p}")
    return p.read_bytes()
def boot_id(parts):
    h=hashlib.sha1()
    for p in parts:
        h.update(p); h.update(struct.pack("<I",len(p)))
    return h.digest()

@dataclass(frozen=True)
class Policy:
    loader: str
    ram: str
    kernel: str
    ramdisk: str
    base_dtb: str
    base_config: str
    direct_dtb: str
    stable_release: str

# No CLI parameters may override these pins. Tests use a separate in-process fixture.
PROD=Policy(
    "0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc",
    "4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8",
    "60f65aa10e45708df42a5a6d8af2826f00bdae1a906e6b551e4232a86a52f4f2",
    "be18eaa94821c98e17eb9a96fb8500170ddbf97afa4b6a5027b21a86ccfab6e9",
    "7aa5cee0b12b462ae85f3a7405096b428fc087c96f7650fabfe949a99c93f05d",
    "d15da3593497ce256701b2a757a79f997d28f329158ac25f5331c3c52e1d407c",
    "385d97e70b1569cae9af9eb215e7f7012760fb0850f6ceeca0949771ac90139b",
    STABLE_RELEASE)

def parse_boot(raw):
    need(PAGE<=len(raw)<=MAX_BOOT,"bad boot image length")
    h=raw[:PAGE]
    u=lambda i:struct.unpack_from("<I",h,i)[0]
    need(h[:8]==b"ANDROID!" and (u(36),u(40),u(1644))==(PAGE,2,1660),"not pinned Android boot v2 layout")
    need((u(12),u(20),struct.unpack_from("<Q",h,1652)[0])==(0x10008000,0x11000000,0x11f00000),"unexpected boot addresses")
    need(h[64:576].split(b"\0",1)[0].count(b"androidboot.flame_sensor_registry=1")==1,"R7 sensor boot flag missing/duplicated")
    off=PAGE; parts=[]; offsets=[]
    for i in FIELDS:
        size=u(i); end=off+align(size)
        need(end<=len(raw) and not any(raw[off+size:end]),"invalid part extent/padding")
        offsets.append(off); parts.append(raw[off:off+size]); off=end
    need(off==len(raw) and h[576:596]==boot_id(parts),"tail or boot ID mismatch")
    need(parts[0] and parts[1] and parts[4] and not parts[2] and not parts[3],"unexpected second/recovery component")
    return h,parts,offsets

def compose(header,parts):
    need(len(parts)==5 and all(len(x)<=0xffffffff for x in parts),"invalid boot components")
    h=bytearray(header)
    for i,p in zip(FIELDS,parts):
        struct.pack_into("<I",h,i,len(p))
    h[576:596]=boot_id(parts)
    raw=bytes(h)+b"".join(p+bytes(align(len(p))-len(p)) for p in parts)
    got_h,got_parts,_=parse_boot(raw)
    need(got_h==bytes(h) and got_parts==list(parts),"repack self-verification failed")
    return raw

@dataclass
class Record:
    name: str
    header: bytes
    prefix: bytes
    body: bytes
    raw: bytes

def walk_cpio(raw):
    pos=0; records=[]; names=set()
    need(len(raw)<=MAX_RAW,"ramdisk too large")
    while pos+110<=len(raw):
        start=pos; h=raw[pos:pos+110]
        need(h[:6]==b"070701","invalid CPIO newc header")
        try: fields=[int(h[6+n*8:14+n*8],16) for n in range(13)]
        except ValueError as e: raise Reject("bad CPIO metadata") from e
        size,namesize=fields[6],fields[11]
        need(fields[12]==0 and 1<=namesize<=4096 and size<=32*1024**2,"invalid CPIO extent/check")
        e=pos+110+namesize
        need(e<=len(raw) and raw[e-1:e]==b"\0","invalid CPIO name")
        try: name=raw[pos+110:e-1].decode("utf-8")
        except UnicodeError as exc: raise Reject("invalid CPIO UTF-8") from exc
        need(name not in names and "\0" not in name,"duplicate CPIO path")
        names.add(name)
        p=align(e,4); end=align(p+size,4)
        need(end<=len(raw) and not any(raw[e:p]) and not any(raw[p+size:end]),"invalid CPIO pad/data")
        records.append(Record(name,h,raw[pos+110:p],raw[p:p+size],raw[start:end]))
        pos=end
        if name=="TRAILER!!!":
            need(size==0 and not any(raw[pos:]) and len(raw)==align(pos,512),"invalid CPIO trailer/tail")
            need(tuple(r.name for r in records)==RECORDS,"CPIO schema/early module list changed")
            return records
    raise Reject("missing CPIO trailer")

def unpack_gzip(raw, limit=MAX_RAW):
    # A bounded reader avoids accepting arbitrarily large decompressed input.
    import io
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as g:
            out=g.read(limit+1)
            need(len(out)<=limit and not g.read(1),"oversize gzip")
            return out
    except (OSError, EOFError) as e:
        raise Reject("corrupted gzip") from e

def elf_module(raw):
    need(len(raw)>=64 and raw[:6]==b"\x7fELF\x02\x01","not ELF64 little-endian")
    x=struct.unpack_from("<16sHHIQQQIHHHHHH",raw)
    need(x[1]==1 and x[2]==183 and x[11]==64 and 0<x[12]<=16384 and x[13]<x[12],"wrong ELF class/type/arch")
    off,num,idx=x[6],x[12],x[13]
    need(off>=64 and off+num*64<=len(raw),"ELF section table extent")
    rows=[struct.unpack_from("<IIQQQQIIQQ",raw,off+n*64) for n in range(num)]
    def body(row):
        if row[1]==8: return b""
        need(row[4]+row[5]<=len(raw),"ELF section data extent")
        return raw[row[4]:row[4]+row[5]]
    names=body(rows[idx]); sections={}
    for row in rows:
        p=row[0]
        need(p<len(names) and names.find(b"\0",p)>=p,"ELF string table extent")
        n=names[p:names.find(b"\0",p)]
        if n in (b".modinfo",b"__versions",b".BTF",b".BTF.base"):
            need(n not in sections,"duplicate required ELF section")
            sections[n]=body(row)
    need(all(sections.get(n) for n in (b".modinfo",b"__versions",b".BTF",b".BTF.base")),"module lacks modinfo / CRC / BTF")
    # BTF header magic for ARM64 little-endian.
    need(sections[b".BTF"][:2]==b"\x9f\xeb" and sections[b".BTF.base"][:2]==b"\x9f\xeb","bad BTF header")
    meta={}
    for field in sections[b".modinfo"].split(b"\0"):
        if b"=" in field:
            k,v=field.split(b"=",1)
            if k in (b"name",b"vermagic",b"depends"):
                need(k not in meta,"duplicate module metadata")
                meta[k]=v.decode("ascii")
    need(all(k in meta for k in (b"name",b"vermagic",b"depends")),"missing module metadata")
    versions=sections[b"__versions"]; need(len(versions)%64==0,"invalid CRC record size")
    crcs={}
    for crc,name in struct.iter_unpack("<Q56s",versions):
        name=name.split(b"\0",1)[0].decode("ascii")
        need(name and name not in crcs and crc <= 0xffffffff,"invalid CRC record")
        crcs[name]=crc
    need("module_layout" in crcs,"missing module_layout ABI CRC")
    return meta,crcs

def symvers(raw):
    result={}
    for l in raw.decode("utf-8").splitlines():
        f=l.split(); need(len(f)>=4,"bad Module.symvers row")
        v=int(f[0],16); key=f[1]
        need(v<=0xffffffff and (key not in result or result[key]==v),"conflicting symvers")
        result[key]=v
    need(result,"empty Module.symvers")
    return result

def config(raw):
    d={}
    for l in raw.decode("utf-8").splitlines():
        m=re.fullmatch(r"(CONFIG_[A-Z0-9_]+)=(.*)",l)
        if m: key,v=m.groups()
        else:
            m=re.fullmatch(r"# (CONFIG_[A-Z0-9_]+) is not set",l)
            if not m: continue
            key,v=m[1],"n"
        need(key not in d,"duplicate config entry")
        d[key]=v
    return d

def config_check(base,new):
    a,b=config(base),config(new)
    required={"CONFIG_VIDEO_QCOM_VENUS":"m","CONFIG_OF_DYNAMIC":"y",
              "CONFIG_VIDEO_QCOM_IRIS":"n","CONFIG_OF_OVERLAY":"n",
              "CONFIG_MODVERSIONS":"y","CONFIG_EXTENDED_MODVERSIONS":"n",
              "CONFIG_DEBUG_INFO_BTF_MODULES":"y","CONFIG_MODULE_SIG_FORCE":"n"}
    for k,v in required.items():
        need(b.get(k,"n")==v, f"wrong experimental config {k}")
    changes={k:(a.get(k,"n"),b.get(k,"n")) for k in set(a)|set(b) if a.get(k,"n")!=b.get(k,"n")}
    need(changes.get("CONFIG_VIDEO_QCOM_VENUS")==("n","m") and changes.get("CONFIG_OF_DYNAMIC")==("n","y"),"not a new OF_DYNAMIC Venus=m configuration")
    need(set(changes)<= {"CONFIG_VIDEO_QCOM_VENUS","CONFIG_OF_DYNAMIC","CONFIG_LOCALVERSION"},"unapproved config changes: "+str(sorted(changes)))
    if "CONFIG_LOCALVERSION" in changes:
        need("venus" in changes["CONFIG_LOCALVERSION"][1].lower(),"unexpected LOCALVERSION change")
    return dict(sorted(changes.items()))

@dataclass
class Base:
    loader: bytes
    ram: bytes
    header: bytes
    parts: list
    records: list
    cfg: bytes

def sums_for(kit):
    vals={}
    for l in read(Path(kit)/"SHA256SUMS",4096).decode("ascii").splitlines():
        f=l.split(); need(len(f)==2 and f[1] not in vals and locked_digest(f[0]),"bad kit checksum manifest")
        vals[f[1]]=f[0]
    return vals

def load_base(kit, base_config, policy=PROD):
    loader=read(Path(kit)/"1-loader.img"); ram=read(Path(kit)/"2-ram.img"); cfg=read(base_config,4*1024**2)
    need((sha(loader),sha(ram),sha(cfg))==(policy.loader,policy.ram,policy.base_config),"not exact R7 base loader/RAM/config")
    need(sums_for(kit)=={"1-loader.img":policy.loader,"2-ram.img":policy.ram},"wrong R7 checksum manifest")
    h,p,_=parse_boot(ram)
    need((sha(p[0]),sha(p[1]),sha(p[4]))==(policy.kernel,policy.ramdisk,policy.base_dtb),"wrong R7 part hash")
    rs=walk_cpio(unpack_gzip(p[1]))
    for r in rs:
        if r.name.startswith("drivers/") and r.name.endswith(".ko"):
            meta,_=elf_module(r.body)
            need(meta[b"vermagic"]==policy.stable_release+" "+MAGIC_TAIL,"wrong R7 old boot module release")
    return Base(loader,ram,h,p,rs,cfg)

@dataclass
class Inputs:
    image_gz: bytes
    image: bytes
    dtb: bytes
    modules: dict
    lock: dict
    config_changes: dict
    crcs: dict

def inspect_inputs(base,out,early,dtb,policy=PROD):
    out,early=Path(out),Path(early)
    release=read(out/"include/config/kernel.release",4096).decode("ascii").strip()
    need(release!=policy.stable_release and "venus" in release.lower() and re.fullmatch(r"[A-Za-z0-9._+\-]{1,160}",release) is not None and not release.endswith(("-f25-r7","-f25-r8")),"release must be unique experimental Venus (not stable)")
    conf=read(out/".config",4*1024**2); changes=config_check(base.cfg,conf)
    sv=read(out/"Module.symvers",32*1024**2); syms=symvers(sv)
    kg=read(out/"arch/arm64/boot/Image.gz"); image=read(out/"arch/arm64/boot/Image",MAX_RAW)
    need(unpack_gzip(kg)==image and image[56:60]==b"ARMd" and b"Linux version "+release.encode()+b" " in image,"raw Image/gzip/ARM64/release mismatch")
    direct=read(dtb,2*1024**2)
    need(sha(direct)==policy.direct_dtb and direct!=base.parts[4],"wrong experimental direct disabled DTB (pinned exact)")
    paths=list(early.rglob("*.ko"))
    need(len(paths)==len(EARLY) and {p.name for p in paths}==EARLY and all(not p.is_symlink() for p in paths),"expected exactly eight early boot modules; Venus/gate/additional auto-load forbidden")
    mod={p.name:read(p,32*1024**2) for p in paths}
    old={Path(r.name).name:r.body for r in base.records if r.name.startswith("drivers/") and r.name.endswith(".ko")}
    counts={}
    for name,v in sorted(mod.items()):
        meta,crc=elf_module(v); bm,_=elf_module(old[name])
        need(v!=old[name] and meta[b"vermagic"]==release+" "+MAGIC_TAIL,f"old/wrong kernel module: {name}")
        need(meta[b"name"]==bm[b"name"] and meta[b"depends"]==bm[b"depends"],f"module identity/dependency changed: {name}")
        for sym,value in crc.items():
            need(syms.get(sym)==value,f"symbol CRC mismatch in {name}: {sym}")
        counts[name]=len(crc)
    lock={"schema":1,"purpose":"Flame Venus decoder research RAM only","release":release,
          "r7_loader_sha256":policy.loader,"r7_ram_sha256":policy.ram,"r7_config_sha256":policy.base_config,
          "config_sha256":sha(conf),"module_symvers_sha256":sha(sv),"image_sha256":sha(image),
          "image_gz_sha256":sha(kg),"direct_dtb_sha256":sha(direct),
          "early_modules_sha256":{k:sha(v) for k,v in sorted(mod.items())}}
    return Inputs(kg,image,direct,mod,lock,changes,counts)

def strict_json(raw):
    def pairs(items):
        result={}
        for k,v in items:
            need(k not in result,"duplicate JSON lock field")
            result[k]=v
        return result
    try: return json.loads(raw,object_pairs_hook=pairs)
    except json.JSONDecodeError as e: raise Reject("malformed JSON lock") from e

def validate_lock(given, inputs):
    need(isinstance(given,dict) and given==inputs.lock,"build inputs do not exactly match the independent reviewed SHA lock")

def rebuild_ram(base,inputs):
    need(set(inputs.modules)==EARLY,"auto-load module mismatch")
    result=[]
    for r in base.records:
        name=Path(r.name).name
        if r.name==f"drivers/{name}" and name in EARLY:
            data=inputs.modules[name]
            h=r.header[:54]+f"{len(data):08x}".encode()+r.header[62:]
            result.append(h+r.prefix+data+bytes(align(len(data),4)-len(data)))
        else:
            result.append(r.raw)
    raw=b"".join(result);raw+=bytes(align(len(raw),512)-len(raw))
    walk_cpio(raw)
    return gzip.compress(raw,compresslevel=9,mtime=0)

def verify_pair(base,inputs,candidate,loader):
    need(loader==base.loader,"loader was changed")
    h,p,offsets=parse_boot(candidate)
    need(all(h[i]==base.header[i] for i in range(PAGE) if i not in MUTABLE),"immutable boot header byte changed")
    need(p[0]==inputs.image_gz and unpack_gzip(p[0])==inputs.image and p[4]==inputs.dtb,"new Image or exact direct DT mismatch")
    need(p[2:4]==base.parts[2:4] and not any(p[2:4]),"second/recovery changed")
    a=base.records; b=walk_cpio(unpack_gzip(p[1]))
    need(len(a)==len(b)==len(RECORDS),"CPIO record count changed")
    changed=0
    for x,y in zip(a,b):
        need(x.name==y.name and x.prefix==y.prefix,"CPIO record names/prefix changed")
        n=Path(x.name).name
        if x.name==f"drivers/{n}" and n in EARLY:
            need(x.header[:54]+x.header[62:]==y.header[:54]+y.header[62:] and y.body==inputs.modules[n],"early module CPIO header/data mismatch")
            changed+=1
        else:
            need(x.raw==y.raw,f"nonmodule CPIO bytes changed: {x.name}")
    need(changed==8,"not exactly eight early boot modules replaced")
    return {"kind":"offline verified RAM container — not hardware validation","release":inputs.lock["release"],
            "loader_sha256":sha(loader),"ram_sha256":sha(candidate),"ram_bytes":len(candidate),
            "kernel_sha256":sha(p[0]),"direct_dtb_sha256":sha(p[4]),"ramdisk_sha256":sha(p[1]),
            "boot_id":h[576:596].hex(),"section_offsets":offsets,
            "updated_early_modules":changed,"unchanged_nonmodule_cpio_records":len(a)-changed,
            "unchanged_cmdline":True,"unchanged_second_recovery":True,
            "no_venus_autoload":True,"config_changes":inputs.config_changes,
            "early_module_crc_counts":inputs.crcs,"lock":inputs.lock}

def compose_verified(base,inputs):
    ram=rebuild_ram(base,inputs)
    result=compose(base.header,[inputs.image_gz,ram,base.parts[2],base.parts[3],inputs.dtb])
    return result,verify_pair(base,inputs,result,base.loader)

def write_kit(dest,base,inputs):
    dest=Path(dest)
    need(not dest.is_symlink(),"destination symlink: refuse overwrite")
    dest=dest.resolve()
    need(not dest.exists(),"destination exists: refuse overwrite")
    need(dest.parent.is_dir(),"destination parent missing")
    data,report=compose_verified(base,inputs)
    # Files only. New directory; no device/partition action, no boot command.
    # Create after full verification; exclusive creation avoids accidental overwrites.
    dest.mkdir()
    try:
        for name,content in (("1-loader.img",base.loader),("2-ram.img",data),
                              ("REPACK-VERIFICATION.json",(json.dumps(report,indent=2)+"\n").encode()),
                              ("SHA256SUMS",f"{sha(base.loader)}  1-loader.img\n{sha(data)}  2-ram.img\n".encode())):
            with (dest/name).open("xb") as f: f.write(content)
    except Exception:
        # Preserve partial output as evidence, never overwrite/delete another directory.
        raise
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["check-base","inspect","pack","verify"])
    for n in ("base-kit","base-config"):p.add_argument("--"+n,type=Path,required=True)
    for n in ("out","early-modules","direct-dtb","lock","dest","kit"):p.add_argument("--"+n,type=Path)
    a=p.parse_args()
    try:
        base=load_base(a.base_kit,a.base_config)
        if a.action=="check-base":
            report={"verified":True,"stable_r7_loader":PROD.loader,"stable_r7_ram":PROD.ram,
                    "parts":[{"bytes":len(x),"sha256":sha(x)} for x in base.parts],"records":[r.name for r in base.records]}
        else:
            need(a.out and a.early_modules and a.direct_dtb,"require --out --early-modules --direct-dtb")
            ins=inspect_inputs(base,a.out,a.early_modules,a.direct_dtb)
            if a.action=="inspect":
                report=ins.lock # Proposed lock only; review independently before pack.
            else:
                need(a.lock,"require independently reviewed --lock")
                validate_lock(strict_json(read(a.lock,64*1024)),ins)
                if a.action=="pack":
                    need(a.dest,"require new --dest")
                    # Refuse destinations anywhere under immutable input trees.
                    need(not a.dest.is_symlink(),"destination symlink: refuse overwrite")
                    d=a.dest.resolve()
                    for protected in (a.base_kit,a.base_config.parent,a.out,a.early_modules,a.direct_dtb.parent):
                        need(not d.is_relative_to(protected.resolve()),"destination under an input tree")
                    report=write_kit(d,base,ins)
                else:
                    need(a.kit,"require --kit")
                    loader=read(a.kit/"1-loader.img");ram=read(a.kit/"2-ram.img")
                    need(sums_for(a.kit)=={"1-loader.img":sha(loader),"2-ram.img":sha(ram)},"candidate checksum manifest mismatch")
                    report=verify_pair(base,ins,ram,loader)
        print(json.dumps(report,indent=2))
    except (Reject,OSError,UnicodeError,struct.error,ValueError) as e:
        p.exit(1,f"REFUSED: {e}\n")
if __name__=="__main__":main()
