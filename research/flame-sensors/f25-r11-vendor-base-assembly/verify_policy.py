#!/usr/bin/env python3
"""Read-only R11 effective-policy verification using already audited exact R10 policy DB.
The analysis-only DB is not distributed or installed; R11 CIL is byte-identical R10.
"""
import argparse, ctypes as C
from pathlib import Path
import assemble as A
import prepare_payloads as P
AUDIT_DB_SHA='133ead933f3d33a8b31fea0939919cb6d59c12687a41ba2e124dc43665313e9c'
POLICY_CIL='/etc/selinux/vendor_sepolicy.cil'
FILE_CONTEXT='/etc/selinux/vendor_file_contexts'
PROP_SHA='a676d07ad5a01b2bb6166f8f407bca0ed058d1db4efd0e6ddadc92e6e42b28ae'
p=argparse.ArgumentParser(__doc__)
for k in ('base','target','audit-db','libsepol','diag','proactive'):p.add_argument('--'+k,type=Path,required=True)
a=p.parse_args()
base=A.local_file(a.base);target=A.local_file(a.target)
A.req(A.sha(base)==A.R10_SHA and not base.samefile(target),'exact immutable base')
if A.FROZEN_R11_SHA:A.req(A.sha(target)==A.FROZEN_R11_SHA,'target SHA')
for path in (POLICY_CIL,FILE_CONTEXT):
    A.req(A.h(A.cat(base,path))==A.PROTECTED[path]==A.h(A.cat(target,path)),('unchanged policy',path))
old=A.cat(base,P.APPEND);new=A.cat(target,P.APPEND)
A.req(A.h(old)==A.PINNED[P.APPEND][0],'old property context SHA')
frags=[A.local_file(a.diag).read_bytes(),A.local_file(a.proactive).read_bytes()]
for b,(_,_,ident,size) in zip(frags,P.FRAGMENTS):A.req(A.h(b)==ident and len(b)==size,'reviewed fragment SHA')
A.req(P.check_append(old,frags)==new and A.h(new)==PROP_SHA,'exact unique property names/type mapping')
db=A.local_file(a.audit_db)
A.req(A.sha(db)==AUDIT_DB_SHA,'exact reviewed R10 structural-only policy DB')
L=C.CDLL(str(A.local_file(a.libsepol)));libc=C.CDLL(None)
libc.fopen.argtypes=[C.c_char_p,C.c_char_p];libc.fopen.restype=C.c_void_p;libc.fclose.argtypes=[C.c_void_p]
L.sepol_set_policydb_from_file.argtypes=[C.c_void_p]
L.sepol_context_to_sid.argtypes=[C.c_char_p,C.c_size_t,C.POINTER(C.c_uint32)]
L.sepol_string_to_security_class.argtypes=[C.c_char_p,C.POINTER(C.c_uint16)]
L.sepol_string_to_av_perm.argtypes=[C.c_uint16,C.c_char_p,C.POINTER(C.c_uint32)]
L.sepol_compute_av.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.c_uint32,C.POINTER(C.c_uint32)]
f=libc.fopen(str(db).encode(),b'rb');A.req(f and L.sepol_set_policydb_from_file(f)==0,'read-only policy DB load');libc.fclose(f)
def sid(s):
 b=s.encode();x=C.c_uint32();A.req(L.sepol_context_to_sid(b,len(b),C.byref(x))==0,('policy context',s));return x
cnt=0
def av(src,dst,cl,perm,expect):
 global cnt;cnt+=1
 x=sid('u:r:'+src+':s0');y=sid('u:object_r:'+dst+':s0')
 k=C.c_uint16();m=C.c_uint32();d=(C.c_uint32*5)()
 A.req(not L.sepol_string_to_security_class(cl.encode(),C.byref(k)) and not L.sepol_string_to_av_perm(k,perm.encode(),C.byref(m)) and not L.sepol_compute_av(x,y,k,m,d),'AV computation')
 A.req(bool(d[0]&m.value)==expect,('AV differs',src,dst,cl,perm,expect))
actors=('vendor_flame_ssc_gate','sensors','vendor_init')
others=('hal_sensors_default','hal_camera_default','hal_audio_default','untrusted_app')
ready='vendor_flame_ssc_ready_prop';first='vendor_flame_first_hal_prop';svc='init_service_status_prop'
for src in actors+others:
 for dst in (ready,first,svc):
  for perm in ('read','open','getattr','map'):av(src,dst,'file',perm,src in actors or dst==svc)
  av(src,dst,'property_service','set',(src,dst) in ((actors[0],ready),(actors[2],first)))
print('PASS exact old policy CIL and file contexts, six new nonpersist exact property names use existing types,',cnt,'effective allowed+denied AV checks. Historical R10 strict differential unchanged because CIL identical; not deployed.')
