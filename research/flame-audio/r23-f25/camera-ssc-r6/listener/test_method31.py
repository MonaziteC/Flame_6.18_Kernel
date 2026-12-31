#!/usr/bin/env python3
"""Test actual transformed pinned ID31 function against private resolver (host only)."""
import ast, ctypes as C, subprocess as S, sys, tempfile as T
from pathlib import Path as P
src,up=map(lambda x:P(x).resolve(),sys.argv[1:])
original=S.check_output(['git','-C',up,'show','84e3eff90ab902b39ec07eb1b4a87d796b507fcc:src/apps_std_imp.c'],text=True)
a=original.index('__QAIC_HEADER(apps_std_stat)(')
b=original.index('__QAIC_HEADER(apps_std_ftrunc)(',a)
body=original[a:b].split('\n__QAIC_HEADER_EXPORT int')[0]
tree=ast.parse((src/'build_private_sdsp.py').read_text())
edits=next(ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='edits' for t in n.targets))
for old,new in edits:
    assert body.count(old)==1
    body=body.replace(old,new)
pre=r'''
#define _GNU_SOURCE
#include <sys/stat.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include "flame_sensor_paths.h"
#define __QAIC_HEADER(x) x
#define __QAIC_IMPL_ATTRIBUTE
#define AEE_SUCCESS 0
#define AEE_EFILE EIO
#define ERRNO errno
#define FASTRPC_ATRACE_BEGIN_L(...)
#define FASTRPC_ATRACE_END_L(...)
#define VERIFY_EPRINTF(...)
#define VERIFY(x) do {if(!(x)) goto bail;}while(0)
#define VERIFYM(x,e,...) do{if(!(x)){nErr=e;goto bail;}}while(0)
#define VERIFYC(x,e) do{if(!(x)){nErr=e;goto bail;}}while(0)
#define PROFILE_ALWAYS(a,x) do{(void)(a);x;}while(0)
#define ADSP_LIBRARY_PATH "ADSP_LIBRARY_PATH"
typedef int apps_std_FILE;
typedef struct {uint64_t dev,ino,mode,nlink,rdev,size,atime,atimensec,mtime,mtimensec,ctime,ctimensec;} apps_std_STAT;
struct apps_std_info {union{FILE*stream;}u;};
static struct apps_std_info fixture;
static unsigned opened,closed;
unsigned get_opened(void){return opened;} unsigned get_closed(void){return closed;}
static int apps_std_fopen_with_env(const char *e,const char *d,const char *n,const char *m,apps_std_FILE*ps){
 (void)e;(void)d;++opened;
 fixture.u.stream=flame_fopen("/vendor/dsp/known.so",m);
 if(!fixture.u.stream)return errno;*ps=1;return 0;
}
static int apps_std_FILE_get(apps_std_FILE ps,struct apps_std_info**info){if(ps!=1)return EINVAL;*info=&fixture;return 0;}
static void apps_std_fclose(apps_std_FILE ps){if(ps!=1)abort();++closed;fclose(fixture.u.stream);}
static void apps_std_FILE_free(struct apps_std_info*info){(void)info;}
'''
with T.TemporaryDirectory(prefix='flame-r6-stat-',dir='/dev/shm') as td,T.TemporaryDirectory() as obj:
    root=P(td);out=P(obj);ram=root/'ram';conf=root/'config';dsp=root/'dsp';rfsa=root/'rfsa'
    for d in (ram,ram/'registry',conf,dsp,rfsa):d.mkdir()
    (ram/'sns_reg_version').write_text('V');(ram/'registry/cal').write_text('AB');(conf/'board.json').write_text('C');(dsp/'known.so').write_text('S')
    code=out/'fixture.c';code.write_text(pre+'\nint '+body)
    defs=dict(FLAME_RAM_ANCHOR=root,FLAME_RAM_RELATIVE='ram',FLAME_RAM_ROOT=ram,FLAME_DSP_ROOT=dsp,FLAME_CONFIG_ROOT=conf,FLAME_RFSA_ROOT=rfsa)
    so=out/'fixture.so'
    S.run(['cc','-std=gnu11','-shared','-fPIC','-pthread','-I',str(src),*['-D'+k+'="'+str(v)+'"' for k,v in defs.items()],str(src/'flame_sensor_paths.c'),str(code),'-o',str(so)],check=True)
    lib=C.CDLL(str(so),use_errno=True);assert lib.flame_registry_ready()==0
    fn=lib.apps_std_stat;fn.argtypes=[C.c_char_p,C.POINTER(C.c_uint64)]
    import stat
    def ck(path,kind=None,size=None):
        dst=(C.c_uint64*12)();res=fn(path.encode(),dst)
        assert (res==0)==(kind is not None),(path,res,C.get_errno())
        if kind is not None:assert kind(dst[2]) and (size is None or dst[5]==size),(path,list(dst))
    for pre in ('/persist/sensors/registry','/mnt/vendor/persist/sensors/registry'):
        for tail in ('','/registry','/config','/registry/','/config/'):ck(pre+tail,stat.S_ISDIR)
        ck(pre+'/registry/cal',stat.S_ISREG,2);ck(pre+'/registry/../sns_reg_version',stat.S_ISREG,1)
        for bad in ('/registry/nope','/registry//cal','/registry/../../outside','XYZ/a'):ck(pre+bad)
    ck('/vendor/etc/sensors/config',stat.S_ISDIR)
    ck('/vendor/etc/sensors/config/board.json',stat.S_ISREG,1)
    (ram/'registry/link').symlink_to('/dev/null')
    ck('/persist/sensors/registry/registry/link');ck('/dev/null');ck('/sys/devices/soc0/serial_number')
    assert lib.get_opened()==lib.get_closed()==0
    ck('known.so',stat.S_ISREG,1)
    assert lib.get_opened()==lib.get_closed()==1
    print('Actual patched ID31: directory/leaf metadata, exact sentinel alias, traversal/symlink rejection, relative FILE cleanup PASS')
