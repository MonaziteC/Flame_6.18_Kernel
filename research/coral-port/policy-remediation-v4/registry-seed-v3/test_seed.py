#!/usr/bin/env python3
"""Synthetic data only. Test copying and rejection paths, not Android HAL."""
from pathlib import Path
import tempfile, os, subprocess, sys
binary=Path(sys.argv[1] if len(sys.argv)>1 else './seed-host').resolve()
def run(kind):
 with tempfile.TemporaryDirectory() as td:
  base=Path(td);s=base/'source';t=base/'ram';st=base/'stage';leaf=s/'registry'
  leaf.mkdir(parents=True);s.chmod(0o750);leaf.chmod(0o770);t.mkdir();st.mkdir(mode=0o700)
  a=leaf/'lsm6dsr_0';a.write_bytes(bytes(range(256))*75)
  ordinary_mode=0o640 if a.stat().st_uid==1000 or a.stat().st_gid==1000 else 0o644
  a.chmod(ordinary_mode)
  v=s/'sns_reg_version';v.write_bytes(b'fixture_1\n');v.chmod(0o644)
  sr=leaf/'sensors_registry';sr.write_bytes(b'fixture-registry');sr.chmod(0o640)
  ss=leaf/'sensors_settings';ss.write_bytes(b'fixture-settings');ss.chmod(0o644)
  other=s/'unrelated';other.write_bytes(b'not copied')
  if kind=='symlink': (leaf/'link').symlink_to(other)
  elif kind=='hardlink': os.link(a,leaf/'alias')
  elif kind=='nested': (leaf/'sub').mkdir()
  elif kind=='fifo': os.mkfifo(leaf/'fifo')
  elif kind=='world-writable': a.chmod(0o666)
  elif kind=='exec': a.chmod(0o744)
  elif kind=='gid-bit': a.chmod(0o2640)
  elif kind=='huge': a.write_bytes(b'x'*(4*1024*1024+1))
  elif kind=='sum':
   for k in range(5):(leaf/str(k)).write_bytes(b'x'*(4*1024*1024))
  elif kind=='count':
   for n in range(2048):(leaf/str(n)).touch()
  elif kind=='bad-name': (leaf/'.bad').touch()
  elif kind=='no-version': v.unlink()
  elif kind=='empty-version': v.write_bytes(b'')
  elif kind=='huge-version': v.write_bytes(b'x'*4100)
  elif kind=='marker-unreadable': v.chmod(0o200)
  elif kind=='entry-unreadable': a.chmod(0o200)
  elif kind=='settings-stock-unreadable': ss.chmod(0o600)
  elif kind=='no-leaf': a.unlink();sr.unlink();ss.unlink();leaf.rmdir()
  elif kind=='empty': a.unlink();sr.unlink();ss.unlink()
  elif kind=='live': (t/'registry').mkdir();(t/'registry/preserve').write_bytes(b'keep')
  elif kind=='sentinel': (t/'registry').symlink_to(other)
  elif kind=='stale': (st/'registry-candidate').mkdir()
  out=subprocess.run([str(binary),s,t,st],capture_output=True,timeout=5)
  assert (out.returncode==0)==(kind=='ok'),(kind,out)
  if kind=='ok':
   assert not (t/'registry/unrelated').exists()
   b=t/'registry/registry/lsm6dsr_0';assert b.read_bytes()==a.read_bytes() and b.stat().st_mode&0o777==ordinary_mode
   assert (t/'registry/sns_reg_version').read_bytes()==v.read_bytes()
   assert (t/'registry').stat().st_mode&0o777==0o775
   assert (t/'registry/registry').stat().st_mode&0o777==0o775
   assert s.stat().st_mode&0o777==0o750 and leaf.stat().st_mode&0o777==0o770
   assert (t/'registry/registry/sensors_registry').stat().st_mode&0o777==0o664
   assert sr.stat().st_mode&0o777==0o640
   assert (t/'registry/registry/sensors_settings').stat().st_mode&0o777==0o644 and ss.stat().st_mode&0o777==0o644
   assert (t/'registry/registry/sensors_registry').stat().st_uid==sr.stat().st_uid
   assert (t/'registry/registry/sensors_registry').stat().st_gid==sr.stat().st_gid
   assert (t/'registry/registry/sensors_registry').read_bytes()==sr.read_bytes()
   assert (t/'registry/registry/sensors_settings').read_bytes()==ss.read_bytes()
   assert (t/'registry/sns_reg_version').stat().st_mode&0o777==0o644
   assert not any(st.iterdir())
   for p,q in ((s,t/'registry'),(leaf,t/'registry/registry'),(a,b),(v,t/'registry/sns_reg_version')):
    assert (p.stat().st_uid,p.stat().st_gid)==(q.stat().st_uid,q.stat().st_gid)
   b.write_bytes(b'RAM only');assert len(a.read_bytes())==256*75
   assert subprocess.run([str(binary),s,t,st],capture_output=True).returncode
   assert b.read_bytes()==b'RAM only'
  elif kind=='live': assert (t/'registry/preserve').read_bytes()==b'keep'
  elif kind=='sentinel': assert (t/'registry').is_symlink() and other.read_bytes()==b'not copied'
  else: assert not (t/'registry').exists()
cases='ok symlink hardlink nested fifo world-writable exec gid-bit huge sum count bad-name no-version empty-version huge-version marker-unreadable entry-unreadable settings-stock-unreadable no-leaf empty live sentinel stale'.split()
for c in cases:run(c)
print(f'{len(cases)} host scenarios PASS (publication, scope, source immutable, hashes via byte readback, metadata, limits, unsafe shapes, collisions).')
