#!/usr/bin/env python3
"""Prepare pinned F25/R12 + joint R13 in a NEW local source tree. No CI, phone, image or driver activation."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess,tempfile
L=json.loads(Path(__file__).with_name('sources.json').read_text())
def check(path,expected):
 if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected: raise ValueError(f'wrong or missing source {path.name}')
def git(root,*args):return subprocess.check_output(['git','-C',root,*args],text=True).strip()
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 for s in ('ack','project','f25_patches','airbrush','output'):ap.add_argument(s,type=Path)
 a=ap.parse_args()
 ack,project,f25,ab,out=(getattr(a,n).resolve() for n in ('ack','project','f25_patches','airbrush','output'))
 if out.exists() or out.is_relative_to(ack) or out.is_relative_to(project) or out.is_relative_to(ab):
  raise ValueError('choose a separate new source output; no source checkout will be edited')
 if git(ack,'rev-parse','--verify',L['ack']+'^{commit}')!=L['ack']:
  raise ValueError('the exact ACK commit is unavailable')
 history=[(project/p['path'],p['sha256']) for p in L['history']]
 series=[(f25/p,h) for p,h in L['f25_patches'].items()]
 for p,h in series+history+[(ab/n,h) for n,h in L['airbrush_inputs'].items()]:check(p,h)
 out.parent.mkdir(exist_ok=True,parents=True)
 def apply(where,file):subprocess.run(['patch','--binary','--batch','--forward','--no-backup-if-mismatch','--fuzz=0','-p1','-i',str(file)],cwd=where,check=True)
 with tempfile.TemporaryDirectory(dir=out.parent) as temp:
  src=Path(temp)/'source';src.mkdir()
  # Materialize the exact Git object rather than the user's possibly dirty checkout. Sources only.
  with subprocess.Popen(['git','-C',ack,'archive','--format=tar',L['ack']],stdout=subprocess.PIPE) as upstream:
   subprocess.run(['tar','-x','-C',src],stdin=upstream.stdout,check=True)
   if upstream.wait():raise ValueError('failed to materialize immutable ACK')
  for p,_ in series+history:apply(src,p)
  for rel,h in L['history_final'].items():check(src/rel,h)
  apply(src,ab/'0001-floral-host.patch')
  dwc=src/'drivers/pci/controller/dwc'
  for n in L['airbrush_inputs']:
   if n in ('0001-floral-host.patch','flame-ab.dtsi'):continue
   with (dwc/n).open('xb') as fp:fp.write((ab/n).read_bytes())
  with (dwc/'Makefile').open('ab') as fp:fp.write(b'\nobj-y += flame_ab.o\n')
  board=src/'arch/arm64/boot/dts/qcom/sm8150-google-flame.dts'
  with board.open('ab') as fp:fp.write(b'\n'+(ab/'flame-ab.dtsi').read_bytes())
  for rel,h in L['candidate_outputs'].items():check(src/rel,h)
  src.rename(out)
 print('Verified 5 F25, 22 historic patches, 47 pre-integration states and 17 joint outputs; no kernel or device run.')
if __name__=='__main__':main()
