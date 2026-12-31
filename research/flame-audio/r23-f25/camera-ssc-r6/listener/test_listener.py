#!/usr/bin/env python3
import sys, subprocess as sp, pathlib as p, tempfile
src=p.Path(sys.argv[1]).resolve()
base=p.Path(sys.argv[2]).resolve()
s=base.read_text().replace('int errnum,mode,seen,failed,registered;', 'int errnum,mode,seen,failed,registered,io,samples,idles,cleared;\nvoid flame_io_snapshot(uint32_t v[9]){samples++;for(int i=0;i<9;i++)v[i]=i;}\nunsigned alarm(unsigned n){return 0;}')
s=s.replace('if(!strcmp(k,ACK))registered+=*v==\'1\';','if(!strcmp(k,ACK)){registered+=*v==\'1\';cleared+=*v==\'0\';} if(!strcmp(k,BASE "rpc_io")){if(strcmp(v,"0/1/2/3/4/5/6/7/8"))return -1;io++;}')
s=s.replace('p->revents=1;return 1;', 'if(idles++<12){p->revents=0;return 0;}p->revents=1;return 1;')
s=s.replace('failed=registered=seen=0;', 'ack=false;failed=registered=seen=io=samples=idles=cleared=0;')
s=s.replace('registered!=(mode==0)', 'registered!=(mode==0)||cleared!=(mode==0)||io!=(mode==0)||samples!=(mode==0?2:0)')
s=s.replace('ARM64 simulated registration, reverse + exit, and four rejection paths passed','host listener: registration/reverse/stop, nine-field counter snapshot with duplicate suppression, clear ACK on exit, and four startup rejection paths PASS; no Android transport')
with tempfile.TemporaryDirectory() as tmp:
 d=p.Path(tmp);(d/'test.c').write_text(s)
 sp.run(['cc','-I',src,'-O1','-Werror','-Wall','-ffreestanding',d/'test.c','-o',d/'test'],check=True)
 sp.run([d/'test'],check=True)
