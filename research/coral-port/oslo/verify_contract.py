#!/usr/bin/env python3
"""Strict offline AA64 ABI audit. debugfs is always read-only; no Android program is run."""
import argparse, hashlib, json, os, re, struct, subprocess, sys
from pathlib import Path

IMAGES={
 "deecd2e72a689433c8e6b3a291fd91e854da2b286197ce69b793899a0963e589":"actual F15d",
 "3cb73fba55a3bcfc96c9076eab81bc70775b50fe350e0e9f824c5a2b143a69f3":"actual F15d derived camera candidate (unchanged sensor bytes)",
 "a592ec9f59cf13412f067faaa1d200abd5b2f0312812b7ba4ed280e54d26c66d":"F15",
 "ab5a7da5bccbd081ed6b4e4e60fe4754f576b31999018cfa3a15779f839c67e1":"F6 (F7/F15 do not edit these objects)",
}
FILES={
 "/bin/chre_daemon_msm":"9ca0448b7d7f9abf385b5b18b636d564a59c026e560331a637d48998fad2837a",
 "/bin/sscrpcd":"b8087099ff12624c14c7db876e4e90ba77852586a9545bb72920567594a6b404",
 "/lib64/libssc_default_listener.so":"49d17466a00eafee06d80306ea5d54f5d6199cbf9fb6375310a60312514e6f77",
 "/lib64/libsdsprpc.so":"b44ba2d69ba2bf0dc3fbfe96bf59a0b6e01b0e1cf2fb5d11b3fc0852a0adcccd",
 "/etc/init/chre_daemon_msm.rc":"62bf8694710061d8ee22919877052b2b76b7f6137ab0136070dc3a0a958312a3",
 "/etc/chre/preloaded_nanoapps.json":"ef897229dd8d782ec457f433bc273ccf086fc7b64b61683e28f7189ebbe0b508",
 "/dsp/sdsp/oslo.napp_header":"bb99f10790fdb468308476a0dc7db1aa77501b056bbdc78c63d7387a7b0083eb",
 "/dsp/sdsp/oslo.so":"2aa733472bea5b98293288151ae2d57f41afafc28d0d1212ef9bf0b7cf9110f2",
 "/dsp/sdsp/libchre_slpi_skel.so":"55a6184e9ea03fcc6f7e04c81186a93b29021803fa5d0a069e20576a859f85e2",
}
API={"remote_handle_open","remote_handle_invoke","remote_handle_close"}
def require(ok,msg):
    if not ok: raise ValueError(msg)

def symbols(data):
    fd=os.memfd_create("read-only-elf",0)
    try:
        os.write(fd,data)
        proc=subprocess.run(["readelf","-Whd","--dyn-syms",f"/proc/self/fd/{fd}"],check=True,stdout=subprocess.PIPE,
                            text=True,pass_fds=(fd,))
    finally: os.close(fd)
    text=proc.stdout
    require("AArch64" in text and "ELF64" in text,"not AArch64")
    defined=set(); und=set()
    for line in text.splitlines():
        row=line.split()
        if len(row)<8 or not row[0].endswith(":") or row[4] not in ("WEAK","GLOBAL") or row[5] not in ("DEFAULT","PROTECTED"): continue
        typ=row[3];name=row[7]
        if row[6]=="UND":
            if row[4]!="WEAK": und.add((name,typ))
        else:
            defined.add((name.replace("@@","@"),typ))
            if "@@" in name: defined.add((name.split("@@")[0],typ))
    return defined,und,set(re.findall(r"\(NEEDED\).*?\[([^]]+)\]",text)),text
def missing(required, available):
    # STT_NOTYPE at an undefined reference does not impose function/data type.
    return {s for s in required if s not in available and not
            (s[1]=="NOTYPE" and any(n==s[0] for n,t in available))}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vendor",type=Path,required=True);p.add_argument("--debugfs",default="debugfs")
    p.add_argument("--so",type=Path,required=True)
    p.add_argument("--bionic",type=Path,required=True,help="directory of actual ARM64 libc, libm, libdl, liblog OR official API34 NDK stubs (marked accordingly)")
    p.add_argument("--provider-kind",choices=("ndk-stubs","device-copy"),required=True)
    a=p.parse_args()
    with a.vendor.open("rb") as stream: sha=hashlib.file_digest(stream,"sha256").hexdigest()
    require(sha in IMAGES,"unrecognized raw vendor image; stop")
    print("vendor:",IMAGES[sha],sha)
    parts={}
    for f,d in FILES.items():
        parts[f]=subprocess.check_output([a.debugfs,"-R","cat "+f,str(a.vendor)],stderr=subprocess.DEVNULL)
        require(hashlib.sha256(parts[f]).hexdigest()==d,f"{f}: mismatch")
    n=parts["/dsp/sdsp/oslo.napp_header"]
    magic,number,version=struct.unpack_from("<4sQI",n,4)
    require(magic==b"NANO" and number==0x476f6f676c001014 and version==5,"wrong Oslo nanoapp")
    require("oslo" in json.loads(parts["/etc/chre/preloaded_nanoapps.json"])["nanoapps"],"not preloaded")
    require(b"    oneshot" in parts["/etc/init/chre_daemon_msm.rc"],"changed service")
    new,imports,needed,elf=symbols(a.so.read_bytes()); stock,*_=symbols(parts["/lib64/libsdsprpc.so"])
    require(re.search(r"\(SONAME\).*?\[libflame_chre_sdsp.so\]",elf),"wrong SONAME")
    for name in ("/bin/chre_daemon_msm","/lib64/libssc_default_listener.so"):
        _,im,names,_=symbols(parts[name])
        require("libsdsprpc.so" in names,name+": changed dependencies")
        overlap={s for s in im if any(n==s[0] for n,t in stock)}
        require({x for x,t in overlap}==API and not missing(overlap,new),name+": RPC ABI mismatch")
        print(name,"all OEM-provider dynamic imports match:",sorted(overlap))
    require(needed=={"libc.so","libm.so","libdl.so","liblog.so"},"new private runtime dependencies")
    avail=set()
    for lib in sorted(needed): avail.update(symbols((a.bionic/lib).read_bytes())[0])
    unresolved=missing(imports,avail)
    require(not unresolved,"missing strong symbol/version/type in "+a.provider_kind+": "+str(sorted(unresolved)))
    print("strong imports resolved:",len(imports),"provider:",a.provider_kind)
    print("Oslo app ID 0x476f6f676c001014, v5; no on-device load or Motion Sense was tested.")
if __name__=="__main__": main()
