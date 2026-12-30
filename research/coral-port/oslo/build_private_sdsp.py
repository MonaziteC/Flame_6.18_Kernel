#!/usr/bin/env python3
"""Build the private, opt-in F15 CHRE SDSP provider from an exact local Qualcomm git snapshot.
Host only. No vendor image, phone connection, binary patch, or global library replacement.
Output is intentionally private to the host; no firmware or vendor ELF is copied.
"""
import argparse, concurrent.futures, hashlib, re, subprocess, tempfile
from pathlib import Path

PIN = "84e3eff90ab902b39ec07eb1b4a87d796b507fcc"
NAME = "libflame_chre_sdsp"
FLAGS = [
    "-O2", "-fPIC", "-fno-short-enums", "-fstack-protector-strong", "-D_FORTIFY_SOURCE=2",
    "-DARM_ARCH_7A", "-DLE_ENABLE", "-DENABLE_UPSTREAM_DRIVER_INTERFACE", "-DUSE_SYSLOG",
    "-DDEFAULT_DOMAIN_ID=2", '-DCONFIG_BASE_DIR="/vendor/etc"',
    '-DMACHINE_NAME_PATH="/sys/firmware/devicetree/base/model"',
    # Omit the implicit current-directory component of the generic DSP search path.
    '-DDEFAULT_DSP_SEARCH_PATHS="/vendor/dsp/sdsp;/vendor/lib/rfsa/adsp;/vendor/dsp"',
]
OLD = """flags = FASTRPC_INIT_ATTACH_SENSORS;
      ioErr = ioctl_init(dev, flags, 0, (unsigned char *)0, 0, -1, 0, 0, 0, 0);
      VERIFYC((!ioErr || errno == ENOTTY || errno == ENXIO || errno == EINVAL),
              AEE_ERPC);"""
NEW = """flags = FASTRPC_INIT_ATTACH_SENSORS;
      ioErr = ioctl_init(dev, flags, 0, (unsigned char *)0, 0, -1, 0, 0, 0, 0);
      /* This private build targets ACK 6.18, which implements ATTACH_SNS.
       * Never continue with an unconfirmed sensor-PD attachment. */
      VERIFYC(!ioErr, AEE_ERPC);"""

def show(repo, path):
    return subprocess.check_output(["git", "-C", repo, "show", PIN+":"+path])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--upstream", required=True, type=Path)
    p.add_argument("--ndk", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args=p.parse_args()
    out=args.out.resolve()
    if out.exists(): raise SystemExit("refusing to overwrite output directory")
    ndk=args.ndk.resolve()
    if not re.search(r"^Pkg.Revision\s*=\s*28\.2\.13676358\s*$",(ndk/"source.properties").read_text(),re.M):
        raise SystemExit("requires official Android NDK r28c")
    tool=ndk/"toolchains/llvm/prebuilt/linux-x86_64/bin"
    cc=tool/"aarch64-linux-android34-clang"
    with tempfile.TemporaryDirectory(prefix="flame-oslo-build-") as temp:
        work=Path(temp)
        # Do not compile caller's modified checkout. Read only exact Git objects.
        names=subprocess.check_output(["git","-C",args.upstream,"ls-tree","-r","--name-only",PIN,"src","inc"],text=True).splitlines()
        for s in names:
            dest=work/s
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(show(args.upstream,s))
        lic=show(args.upstream,"LICENSE.txt")
        if b"SPDX-License-Identifier: BSD-3-Clause" not in lic: raise SystemExit("upstream license changed")
        mk=(work/"src/Makefile.am").read_text()
        group=re.search(r"(?ms)^LIBDSPRPC_SOURCES = (.*?)(?:\n\n)",mk)
        if not group: raise SystemExit("missing upstream source manifest")
        srcs=re.findall(r"([A-Za-z0-9_/]+\.c)\b",group[1])
        if not srcs or len(set(srcs))!=len(srcs): raise SystemExit("invalid source list")
        app=work/"src/fastrpc_apps_user.c"
        data=app.read_text()
        if data.count(OLD)!=1: raise SystemExit("wrong sensorspd implementation; stop")
        # Use the primary SDSP mode as declared on this kernel. Missing secure
        # node can select the normal node; a policy refusal must propagate.
        fnstart = data.index("int open_device_node(int domain_id) {")
        guard = "((errno == ENOENT) || (errno == EACCES))"
        before, function = data[:fnstart], data[fnstart:]
        off = function.index("\n}", function.index("dev = open(secure_dev, O_NONBLOCK)"))
        if function[:off].count(guard) != 1: raise SystemExit("changed device fallback; stop")
        data = before + function[:off].replace(guard, "(errno == ENOENT)") + function[off:]
        # Qualcomm normalizes legacy id 2 to a discovered logical SDSP id
        # when a Level-2 session exists. Validate the resolved actual native
        # device pair (and session zero), not an incorrect numeric-only guard.
        entry=data.index("int open_device_node(int domain_id)")
        call="    get_domain_device_names(domain, &secure_dev, &non_secure_dev);"
        i=data.index(call,entry)+len(call)
        data=data[:i]+"""
    if (sess_id != 0 || !secure_dev || !non_secure_dev ||
        strcmp(secure_dev, "/dev/fastrpc-sdsp-secure") ||
        strcmp(non_secure_dev, "/dev/fastrpc-sdsp")) {
      errno = EACCES;
      return -1;
    }
"""+data[i:]
        app.write_text(data.replace(OLD,NEW))
        discovery=work/"src/fastrpc_domain_discovery_devnode.c"
        data=discovery.read_text()
        key='\tif (strncmp(dn, FASTRPC_DEV_PREFIX, strlen(FASTRPC_DEV_PREFIX)) != 0)'
        if data.count(key)!=1: raise SystemExit("unexpected dynamic-domain discovery")
        discovery.write_text(data.replace(key,'\tif (strcmp(dn,"fastrpc-sdsp") && strcmp(dn,"fastrpc-sdsp-secure"))\n\t\treturn false;\n'+key))
        ioctl=work/"src/fastrpc_ioctl.c"
        data=ioctl.read_text()
        text="  switch (flags) {"
        if data.count(text)!=1: raise SystemExit("unexpected UAPI attach dispatch")
        data=data.replace(text,"  if (flags != FASTRPC_INIT_ATTACH_SENSORS) { errno = EACCES; return -1; }\n"+text)
        ioctl.write_text(data)
        # F15 already supplies the system DMA heap. A policy denial or missing
        # heap must not turn into a second, more privileged allocation path.
        rp=work/"src/rpcmem_linux.c"
        data=rp.read_text()
        start=data.index("  if (dmafd < 0) {",data.index("void rpcmem_init() {"))
        end=data.index("\n  pthread_mutex_unlock(&rpcmt);",start)
        if data[start:end].count("rpcfd = open_device_node(DEFAULT_DOMAIN_ID);")!=1:
            raise SystemExit("changed allocator fallback; stop")
        rp.write_text(data[:start]+'  if (dmafd < 0) {\n    FARF(ERROR, "Flame: system DMA heap unavailable: errno %d", errno);\n  }'+data[end:])
        source = Path(__file__).resolve().parent
        for name in ("flame_sensor_paths.h","flame_sensor_paths.c","flame_sscrpcd.c"):
            (work/"src"/name).write_bytes((source/name).read_bytes())
        # Scope path translation to the upstream apps_std implementation; do
        # not globally interpose libc or affect other vendor processes.
        std=work/"src/apps_std_imp.c"
        data=std.read_text()
        functions=("fopen","freopen","opendir","stat","remove","mkdir","rmdir","rename")
        for fn in functions:
            # Pinned source only, replace calls (including harmless comments),
            # not definitions/headers or identifiers such as apps_std_fopen.
            data,n=re.subn(r"(?<![A-Za-z0-9_])"+fn+r"(?=\s*\()", "flame_"+fn, data)
            if not n: raise SystemExit("expected apps_std path operation missing: "+fn)
        data='#include "flame_sensor_paths.h"\n'+data
        std.write_text(data)
        reverse=work/"src/listener_android.c"
        data=reverse.read_text()
        call="    result = mod_table_invoke(handle, sc, args);"
        if data.count(call)!=1: raise SystemExit("unexpected reverse callback dispatch")
        reverse.write_text('#include "flame_sensor_paths.h"\n'+data.replace(call,call+"\n    if (result == 0) flame_reverse_note();"))
        srcs.append("flame_sensor_paths.c")
        (work/"obj").mkdir()
        def compile_one(filename):
            o=work/"obj"/(filename.replace("/","_")+".o")
            subprocess.run([cc,*FLAGS,"-I",work/"inc","-ffile-prefix-map="+str(work)+"=.","-c",work/"src"/filename,"-o",o],check=True)
            return o
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex: objects=list(ex.map(compile_one,srcs))
        so=work/(NAME+".so")
        subprocess.run([cc,"-shared",*objects,"-Wl,--no-undefined,-z,relro,-z,now,-z,noexecstack,-soname,"+so.name,
                        "-Wl,--build-id=sha1","-ldl","-llog","-lm","-o",so],check=True)
        info=subprocess.check_output([tool/"llvm-readelf","-W","-h","-d","-l","--dyn-syms",so],text=True)
        needed=set(re.findall(r"\(NEEDED\).*?\[([^]]+)\]",info))
        if needed != {"libc.so","libdl.so","liblog.so","libm.so"}: raise SystemExit("unexpected dependencies: "+repr(needed))
        exports={line.split()[-1] for line in info.splitlines() if " GLOBAL " in line and " UND " not in line}
        if not {"remote_handle_open","remote_handle_invoke","remote_handle_close"} <= exports: raise SystemExit("missing CHRE ABI")
        for value in ("ELF64","AArch64","GNU_RELRO","BIND_NOW",so.name):
            if value not in info: raise SystemExit("ELF validation failed: "+value)
        if re.search(r'\((?:RPATH|RUNPATH|TEXTREL)\)',info) or re.search(r'GNU_STACK[^\n]*RWE',info):
            raise SystemExit("unsafe ELF segments or search path")
        listener=work/"flame_sscrpcd"
        subprocess.run([cc,*FLAGS,"-I",work/"inc","-I",work/"src",
                        "-ffile-prefix-map="+str(work)+"=.",
                        "-fPIE","-pie",work/"src/flame_sscrpcd.c",work/"src/adsp_default_listener_stub.c",
                        "-Wl,--no-undefined,-z,relro,-z,now,-z,noexecstack,--build-id=sha1",
                        "-L",work,"-l"+NAME[3:],"-llog","-o",listener],check=True)
        linfo=subprocess.check_output([tool/"llvm-readelf","-Whd","-l","--dyn-syms",listener],text=True)
        if not all(s in linfo for s in ("ELF64","AArch64","GNU_RELRO","BIND_NOW",so.name)):
            raise SystemExit("invalid SSC listener linkage")
        if re.search(r'\((?:RPATH|RUNPATH|TEXTREL)\)',linfo) or re.search(r'GNU_STACK[^\n]*RWE',linfo):
            raise SystemExit("unsafe SSC listener search path")
        out.mkdir(parents=True)
        (out/listener.name).write_bytes(listener.read_bytes())
        (out/"listener-readelf.txt").write_text(linfo)
        print("listener sha256="+hashlib.sha256(listener.read_bytes()).hexdigest())
        (out/so.name).write_bytes(so.read_bytes())
        (out/"LICENSE.upstream.txt").write_bytes(lic)
        (out/"readelf.txt").write_text(info)
        print("upstream="+PIN, "objects="+str(len(objects)), "sha256="+hashlib.sha256(so.read_bytes()).hexdigest(),
              "soname="+so.name,"OFFLINE_ONLY -- no live attach, HAL, radar or gesture proof")

if __name__=="__main__": main()
