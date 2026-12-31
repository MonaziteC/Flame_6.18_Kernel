#!/usr/bin/env python3
"""Host-only exact production lifecycle/worker extraction. No real firmware,
kernel device, MMIO, SCM call or physical test."""
import argparse,re,subprocess,tempfile
from pathlib import Path
P=Path(__file__).resolve().parent
args=argparse.ArgumentParser()
args.add_argument("venus_tree",type=Path,help="patched kernel drivers/media/platform/qcom/venus directory")
a=args.parse_args()
v=(a.venus_tree/'vdec.c').read_text()
h=(a.venus_tree/'helpers.c').read_text()
f=(a.venus_tree/'hfi.c').read_text()
def get(src,n):
 m=re.search(r'^(?:static )?(?:void|int|bool) '+n+r'\([^;]*?\)\n\{.*?^\}',src,re.M|re.S)
 if not m:raise ValueError(n)
 return m.group()
ns=['vdec_flame_source_arm','vdec_flame_source_stop','vdec_flame_session_error','vdec_flame_source_enqueue','vdec_flame_source_work']
isrc='\n\n'.join(get(v,n) for n in ns)
isrc+='\n\n'+get(f,'wait_session_msg')
rsrc=get(h,'venus_helper_release_iris1_session')+'\n\n'+get(v,'vdec_flame_no_session')+'\n\n'+get(v,'vdec_session_release')+'\n\n'+get(v,'vdec_stop_streaming')
io='\n\n'.join(get(v,n) for n in ['vdec_streamoff_ioctl','vdec_reqbufs_ioctl','vdec_qbuf_ioctl','vdec_streamon_ioctl'])
c=(P/'fixture.c').read_text().replace('/* WORKER */',isrc).replace('/* RELEASE */',rsrc).replace('/* IOCTL */',io)
with tempfile.TemporaryDirectory(prefix='flame-venus-lifecycle-') as d:
 a=Path(d)/'f.c';b=Path(d)/'f';a.write_text(c)
 subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-sign-compare','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer',str(a),'-o',str(b)],check=True)
 subprocess.run([str(b)],timeout=15,check=True)
