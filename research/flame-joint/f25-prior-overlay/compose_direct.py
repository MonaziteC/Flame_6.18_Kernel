#!/usr/bin/env python3
"""Compile an offline, disabled Venus direct DTB on a reviewed raw DTB."""
import argparse,hashlib,importlib.util,json,subprocess,tempfile,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
lock=json.loads((HERE/'source-lock.json').read_text())['artifacts']
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main(a):
    src=a.repo/'research/flame-venus/f25-raphael-dt/dt_candidate.py'
    require(sha(src)==lock['dt_candidate_source_sha256'],'reviewed original layout source changed')
    pins={'r7':('r7_raw_dtb','r11_direct_dtb'),'r12':('r12_raw_dtb','r12_direct_dtb_new_reconciled'),'r13':('r13_raw_dtb_current','r13_direct_dtb_current')}
    old,new=(lock[x] for x in pins[a.mode]);require(sha(a.raw)==old,'raw DTB unreviewed')
    require(a.output.parent.is_dir() and not a.output.exists() and not a.output.is_symlink(),'fresh destination required')
    spec=importlib.util.spec_from_file_location('checked_venus',src);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    b=m.FDT(a.raw);m.check_layout(b);text,added=m.emit(b,'direct')
    with tempfile.TemporaryDirectory(dir=a.output.parent) as work:
        w=Path(work);s=w/'direct.dts';o=w/'direct.dtbo';f=w/'direct.dtb';s.write_text(text)
        subprocess.run([str(a.dtc),'-I','dts','-O','dtb','-o',str(o),str(s)],check=True)
        subprocess.run([str(a.fdtoverlay),'-i',str(a.raw),'-o',str(f),str(o)],check=True)
        v=m.FDT(f);m.verify(b,v,'direct',added)
        require(sha(f)==new,'direct output not frozen')
        require(not a.output.exists() and not a.output.is_symlink(),'destination became occupied')
        os.rename(f,a.output)
if __name__=='__main__':
    import sys
    sys.dont_write_bytecode=True
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('repo',type=Path);p.add_argument('mode',choices=['r7','r12','r13']);p.add_argument('raw',type=Path);p.add_argument('output',type=Path);p.add_argument('--dtc',type=Path,required=True);p.add_argument('--fdtoverlay',type=Path,required=True);main(p.parse_args())
