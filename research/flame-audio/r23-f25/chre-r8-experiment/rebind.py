#!/usr/bin/env python3
"""Vendor-only exact DT_NEEDED replacement; no global library or system edit."""
import argparse,hashlib,struct,subprocess
from pathlib import Path as P
ORIG='9ca0448b7d7f9abf385b5b18b636d564a59c026e560331a637d48998fad2837a'
OLD=b'libsdsprpc.so';NEW=b'libflmchre.so'
assert len(OLD)==len(NEW)
sha=lambda b:hashlib.sha256(b).hexdigest()
def transform(b):
 assert sha(b)==ORIG,'not authorized known R5/R6 CHRE daemon'
 assert b[:16].startswith(b'\x7fELF\x02\x01\x01') and struct.unpack_from('<HH',b,16)==(3,183)
 _,_,_,_,phoff,_,_,_,phents,nph,*_=struct.unpack_from('<HHIQQQIHHHHHH',b,16)
 ph=[struct.unpack_from('<IIQQQQQQ',b,phoff+i*phents) for i in range(nph)]
 dy=[x for x in ph if x[0]==2];assert len(dy)==1;_,_,do,_,_,ds,_,_=dy[0]
 d=list(struct.iter_unpack('<QQ',b[do:do+ds]))
 assert sum(t==5 for t,v in d)==sum(t==10 for t,v in d)==1
 st=next(v for t,v in d if t==5);sz=next(v for t,v in d if t==10)
 load=[x for x in ph if x[0]==1 and x[3]<=st<x[3]+x[5] and st+sz<=x[3]+x[5]]
 assert len(load)==1;off=load[0][2]+st-load[0][3];strings=b[off:off+sz]
 def string(v):assert v<sz;return strings[v:strings.index(0,v)]
 needed=[v for t,v in d if t==1];names=[string(v) for v in needed]
 assert names.count(OLD)==1 and NEW not in names and b.count(OLD+b'\0')==1
 pos=off+needed[names.index(OLD)]
 assert b[pos:pos+len(OLD)+1]==OLD+b'\0'
 result=b[:pos]+NEW+b[pos+len(OLD):]
 assert len(result)==len(b) and result[:pos]==b[:pos] and result[pos+len(OLD):]==b[pos+len(OLD):]
 return result,pos
def syms(path):
 s=subprocess.check_output(['readelf','--dyn-syms','-W',str(path)],text=True)
 return {(l.split()[7],l.split()[3],l.split()[4]) for l in s.splitlines() if ' GLOBAL ' in l or ' WEAK ' in l if len(l.split())>7 and l.split()[6]=='UND'}
def deps(p):
 import re
 return re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',subprocess.check_output(['readelf','-dW',str(p)],text=True))
def main():
 p=argparse.ArgumentParser();p.add_argument('original',type=P);p.add_argument('output',type=P);p.add_argument('provider',type=P);a=p.parse_args()
 assert not a.output.exists();b=a.original.read_bytes();c,pos=transform(b);a.output.write_bytes(c);a.output.chmod(0o755)
 x,y=deps(a.original),deps(a.output);assert [str(NEW,'ascii') if i==str(OLD,'ascii') else i for i in x]==y
 assert syms(a.original)==syms(a.output)
 s=subprocess.check_output(['readelf','--dyn-syms','-W',str(a.provider)],text=True);exports={l.split()[7] for l in s.splitlines() if ' GLOBAL ' in l and ' UND ' not in l};want={'remote_handle_open','remote_handle_invoke','remote_handle_close'}
 assert exports==want and want<={i[0] for i in syms(a.output)}
 assert 'Library soname: [libflmchre.so]' in subprocess.check_output(['readelf','-dW',str(a.provider)],text=True)
 bad=bytearray(b);bad[0]^=1
 try:transform(bad)
 except AssertionError:pass
 else:raise AssertionError('wrong input accepted')
 print('only DT_NEEDED string at',hex(pos),'old',sha(b),'new',sha(c),'size',len(c),'provider exports',sorted(exports))
 print('same imports, ordered deps except one replacement; wrong hash rejected')
if __name__=='__main__':main()
