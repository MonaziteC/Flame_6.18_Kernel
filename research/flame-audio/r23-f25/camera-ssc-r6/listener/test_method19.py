#!/usr/bin/env python3
"""Exercise pinned Qualcomm ID19 and dir-list implementations with a real private
resolver and Linux openat2. Only the environment, DSP calls and stream-handle
table are fixtures; never reads any phone calibration."""
from pathlib import Path as P
import ctypes as C, subprocess as SP, tempfile as T, os, sys
H=P(__file__).resolve().parent
if len(sys.argv)!=3:sys.exit("test_method19.py generated-src Qualcomm-checkout")
src,up=map(lambda p:P(p).resolve(),sys.argv[1:])
original=SP.check_output(['git','-C',up,'show','84e3eff90ab902b39ec07eb1b4a87d796b507fcc:src/apps_std_imp.c'],text=True)
fn=original[original.index('int fopen_from_dirlist('):original.index('__QAIC_IMPL_EXPORT int __QAIC_IMPL(apps_std_fopen_with_env_fd)(')]
anchor='  if (strncmp(envvarname, ADSP_LIBRARY_PATH,'
assert fn.count(anchor)==1
pre=r'''
#define _GNU_SOURCE
#include <stdlib.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <stdint.h>
#include "flame_sensor_paths.h"
#define __QAIC_IMPL_EXPORT
#define __QAIC_IMPL(x) x
#define __QAIC_IMPL_ATTRIBUTE
#define AEE_SUCCESS 0
#define AEE_EBADPARM EINVAL
#define AEE_ENOMEMORY ENOMEM
#define FARF(...)
#define FASTRPC_ATRACE_BEGIN_L(...)
#define FASTRPC_ATRACE_END()
#define VERIFY_WPRINTF(...)
#define VERIFY(x) do{if (!(x))goto bail;}while(0)
#define VERIFYC(x,e) do{if (!(x)){nErr=e;goto bail;}}while(0)
#define FREEIF(x) do{free(x);x=0;}while(0)
#define GET_DOMAIN_FROM_EFFEC_DOMAIN_ID(x) x
#define ERRNO errno
#define ADSP_LIBRARY_PATH "ADSP_LIBRARY_PATH"
#define DSP_LIBRARY_PATH "DSP_LIBRARY_PATH"
#define OEM_CONFIG_FILE_NAME "rpc.cfg"
#define RPC_VERSION_FILE_NAME "rpc.ver"
#define TESTSIG_FILE_NAME "testsig"
typedef int apps_std_FILE;
static size_t cpy(char*d,const char*s,size_t n){size_t l=strlen(s);if(n){size_t t=l<n?l:n-1;memcpy(d,s,t);d[t]=0;}return l;}
#define strlcpy cpy
static size_t cat(char*d,const char*s,size_t n){size_t l=strlen(d);if(l>=n)return l+strlen(s);return l+cpy(d+l,s,n-l);}
#define strlcat cat
static int get_current_domain(void){return 2;}
static const char *apps_std_domain_name(int d){return "sdsp";}
static int get_dirlist_from_env(const char*e,char**p){*p=strdup("/vendor/dsp/sdsp;/vendor/lib/rfsa/adsp;/vendor/dsp");return *p?0:ENOMEM;}
static int apps_std_fopen(const char*p,const char*m,int*out){
 FILE*f=flame_fopen(p,m); if(!f)return errno?errno:EIO;
 if(!strcmp(m,"rb")||!strcmp(m,"r")){*out=fgetc(f);}else{*out=fputc(70,f);}
 return fclose(f)?errno:0;
}
int fixture_abs19_allowed(const char*e,const char*d,const char*p,const char*m){return flame_abs19_allowed(e,d,p,m);}
'''
with T.TemporaryDirectory(prefix='r6-fs19-',dir='/dev/shm') as td,T.TemporaryDirectory() as obj:
    root=P(td); out=P(obj);ram=root/'ram';conf=root/'config';dsp=root/'dsp';rf=root/'rfsa'
    for v in [ram,ram/'registry',conf,dsp,rf]:v.mkdir()
    (ram/'sns_reg_version').write_text('V');(ram/'registry/cal').write_text('A')
    (conf/'board.json').write_text('C')
    (dsp/'known.so').write_text('S')
    (root/'outside').write_text('X')
    (ram/'registry/link').symlink_to(root/'outside')
    # bootstrap must precede this deliberate invalid test entry
    (ram/'registry/link').unlink()
    for idx,s in enumerate([fn,fn.replace(anchor,(H/'method19.inc').read_text()+anchor)]):
        code=out/f't{idx}.c';code.write_text(pre+s)
        so=out/f't{idx}.so'
        defs={'FLAME_RAM_ANCHOR':root,'FLAME_RAM_RELATIVE':'ram','FLAME_RAM_ROOT':ram,
              'FLAME_DSP_ROOT':dsp,'FLAME_CONFIG_ROOT':conf,'FLAME_RFSA_ROOT':rf}
        SP.run(['cc','-std=gnu11','-shared','-fPIC','-pthread','-Wall','-Wno-unused-parameter','-Werror','-I',str(src),*['-D'+k+'="'+str(v)+'"' for k,v in defs.items()],str(src/'flame_sensor_paths.c'),str(code),'-o',so],check=True)
        lib=C.CDLL(str(so),use_errno=True)
        assert lib.flame_registry_ready()==0
        f=lib.apps_std_fopen_with_env;f.argtypes=(C.c_char_p,)*4+(C.POINTER(C.c_int),);f.restype=C.c_int
        def ck(p,mode='rb',ok=True,payload=None,env='ADSP_LIBRARY_PATH',dl=';'):
            slot=C.c_int(-9);r=f(env.encode(),dl.encode(),p.encode(),mode.encode(),C.byref(slot))
            assert (r==0)==ok,(idx,p,mode,r,C.get_errno(),slot.value)
            if payload:assert slot.value==ord(payload),(idx,p,slot.value)
        ck('known.so',ok=True,payload='S')
        for prefix in ['/persist/sensors/registry','/mnt/vendor/persist/sensors/registry']:
            for leaf,byte in [('sns_reg_version','V'),('registry/cal','A'),('config/board.json','C')]:
                ck(prefix+'/'+leaf,ok=bool(idx),payload=byte if idx else None)
        ck('/vendor/etc/sensors/config/board.json',ok=bool(idx),payload='C' if idx else None)
        ck('/mnt/vendor/persist/sensors/registry/temp.json','wb',ok=bool(idx),payload='F' if idx else None)
        if idx:assert (ram/'temp.json').read_text()=='F'
        (ram/'registry/link').symlink_to(root/'outside')
        for p in ['/data/local/tmp/no','/dev/null','/vendor/dsp/known.so','/persist/sensors/registryXYZ/cal','/persist/sensors/registry/registry/../../outside','/persist/sensors/registry/registry/link','/persist/sensors/registry/registry//cal','/persist/sensors/registry/unknown','/sys/devices/soc0/serial_number']:
            ck(p,ok=False)
        for file in ['/vendor/etc/sensors/config/board.json','/sys/devices/soc0/soc_id']:
            ck(file,'wb',False)
        for e,sep in [('OTHER',';'),('DSP_LIBRARY_PATHX',';'),('ADSP_LIBRARY_PATH',':')]:
            ck('/persist/sensors/registry/registry/cal',ok=False,env=e,dl=sep)
        (ram/'registry/link').unlink()
        assert (root/'outside').read_text()=='X' and (conf/'board.json').read_text()=='C'
        guard=lib.fixture_abs19_allowed;guard.argtypes=(C.c_char_p,)*4;guard.restype=C.c_bool
        for name in ['soc_id','revision','platform_subtype','platform_subtype_id','hw_platform','platform_version']:
            assert guard(b'ADSP_LIBRARY_PATH',b';',('/sys/devices/soc0/'+name).encode(),b'r')
        print(('R6' if idx else 'R5')+': pinned ID19 reached via exact function; absolute seed/config/temp positive or expected baseline failure; negative destinations, links, mount traversal, read-only writes and env/delimiter lookalikes rejected')
