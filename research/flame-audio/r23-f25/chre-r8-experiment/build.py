#!/usr/bin/env python3
"""Independent private CHRE SDK from exact verified R6 generated source."""
from pathlib import Path as P
import argparse,shutil,subprocess,re,hashlib
HERE=P(__file__).resolve().parent
def one(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b)
def run(*a):subprocess.run([str(x) for x in a],check=True)
p=argparse.ArgumentParser()
for i in ['r6-src','upstream','ndk','out']:p.add_argument('--'+i,type=P,required=True)
a=p.parse_args();r6,up,ndk,out=map(lambda x:x.resolve(),[a.r6_src,a.upstream,a.ndk,a.out])
pinned={'build_private_sdsp.py':'9594df9498f5b279de5103c2f209babbaaeb66cac70e8c636280ff5287633384',
'flame_sensor_paths.c':'4096bfb6d5b064f683235bd8bcd356f9f4eb30b9845d5e142a6729af83412b36',
'flame_sensor_paths.h':'2db6447fcb9c7842649f0118b69b1b705bbceed27a7037f43cdedc43ccf41fb6',
'flame_sscrpcd.c':'955a366bb940a1b2625c98be0a75d496ec2870154abef09b49fea90d867c7549'}
for f,v in pinned.items():
    assert hashlib.sha256((r6/f).read_bytes()).hexdigest()==v,'unexpected base source: '+f
out.mkdir();stage=out/'src';stage.mkdir()
for f in ['flame_sensor_paths.h','flame_sensor_paths.c','flame_sscrpcd.c']:shutil.copyfile(r6/f,stage/f)
for f in ['boundary.h','flame_chre_boundary.c','prepare_native.py']:shutil.copyfile(HERE/f,stage/f)
# CHRE may access only exact factory DSP file families. Registry owner remains
# existing sensors process; no CHRE file access to registry, config or /sys.
f=stage/'flame_sensor_paths.c';s=f.read_text()
s=one(s,'    if (!valid_rel(r->rel)) return reject(EACCES);',
'''    if (!valid_rel(r->rel)) return reject(EACCES);
    if (modify || r->ram || (strcmp(r->root,FLAME_DSP_ROOT)&&strcmp(r->root,FLAME_RFSA_ROOT))) return reject(EACCES);''')
s=one(s,'        if(!strcmp(rr.root,SOCROOT))return strcmp(rr.rel,".")!=0;\n        return !strcmp(rr.root,FLAME_CONFIG_ROOT)&&oneleaf(rr.rel);',
'''        return (!strcmp(rr.root,FLAME_DSP_ROOT)||!strcmp(rr.root,FLAME_RFSA_ROOT))&&
            strcmp(rr.rel,".")!=0;''')
f.write_text(s)
s=(r6/'build_private_sdsp.py').read_text()
s=one(s,'NAME = "libflame_chre_sdsp"','from prepare_native import harden_open,restrict_mod,harden_device,harden_stdio\nNAME = "libflmchre"')
s=s.replace('        app.write_text(data.replace(OLD,NEW))','''        # Keep internal QAIC stubs separate from the narrow AP CHRE interface.
        data='#include <stdbool.h>\\nextern int flame_chre_open_device(void);\\n'+data
        data=harden_device(data)
        start=data.index('int remote_handle_invoke(remote_handle handle,')
        end=data.index('int remote_handle64_invoke(',start)
        body=data[start:end]
        # Upstream hides DSP exit error on legacy calls. CHRE start must never
        # mistake such an error for actual ACK.
        old='    if (is_process_exiting(domain)) {\\n      return 0;\\n    }'
        assert body.count(old)==1
        data=data[:start]+body.replace(old,'')+data[end:]
        start=data.index('int remote_handle_close(remote_handle h)')
        end=data.index('int remote_handle64_close(',start)
        body=data[start:end]
        assert body.count(old)==1
        data=data[:start]+body.replace(old,'')+data[end:]
        app.write_text(harden_open(data.replace(OLD,NEW)))''')
s=one(s,'        for name in ("flame_sensor_paths.h","flame_sensor_paths.c","flame_sscrpcd.c"):','        for name in ("flame_sensor_paths.h","flame_sensor_paths.c","flame_sscrpcd.c","boundary.h","flame_chre_boundary.c"):')
s=one(s,'        std.write_text(data)','        std.write_text(harden_stdio(data))')
s=one(s,'        srcs.append("flame_sensor_paths.c")','        mod=work/"src/mod_table.c"\n        mod.write_text(restrict_mod(mod.read_text()))\n        srcs.extend(["flame_sensor_paths.c","flame_chre_boundary.c"])')
s=one(s,'            subprocess.run([cc,*FLAGS,"-I",work/"inc",',
'''            aliases=["-Dremote_handle_open=flm_rpc_open","-Dremote_handle_invoke=flm_rpc_invoke","-Dremote_handle_close=flm_rpc_close"] if filename!="flame_chre_boundary.c" else []
            subprocess.run([cc,*FLAGS,*aliases,"-I",work/"inc",''')
# Link symbol namespace private; internal static skels remain available locally.
s=one(s,'        subprocess.run([cc,"-shared",*objects,"-Wl,--no-undefined,-z,relro,-z,now,-z,noexecstack,-soname,"+so.name,',
'''        (work/"public.map").write_text("{ global: remote_handle_open; remote_handle_invoke; remote_handle_close; local: *; };")
        subprocess.run([cc,"-shared",*objects,"-Wl,--version-script="+str(work/"public.map"),"-Wl,--no-undefined,-Bsymbolic-functions,-z,relro,-z,now,-z,noexecstack,-soname,"+so.name,''')
beg=s.index('        listener=work/"flame_sscrpcd"')
end=s.index('        (out/so.name).write_bytes',beg)
s=s[:beg]+'        out.mkdir(parents=True)\n'+s[end:]
f=stage/'build_private_sdsp.py';f.write_text(s)
run('python3',f,'--upstream',up,'--ndk',ndk,'--out',out/'obj')
run(ndk/'toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip','--strip-unneeded','-o',out/'libflmchre.so',out/'obj/libflmchre.so')
print('private CHRE SHA256',hashlib.sha256((out/'libflmchre.so').read_bytes()).hexdigest())
