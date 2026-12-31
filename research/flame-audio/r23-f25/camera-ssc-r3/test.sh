set -eu
cc -DHOST_TEST -DMETA_TEST seed.c -o meta && ./meta
cc -DHOST_TEST seed.c -o host
cat >fixture.c <<'C'
#define HOST_TEST
#define main fixture
#include "seed.c"
#undef main
#include <assert.h>
int main(){
 struct stat s={.st_mode=S_IFREG|0644,.st_uid=65534,.st_gid=65534,.st_nlink=1,.st_size=11},t;
 assert(source_file(&s,false,"sns_reg_version",&t));
 assert(!t.st_uid&&t.st_gid==1000&&listener_can_read(&t)&&s.st_uid==65534);
 assert(!source_file(&s,false,"unrelated",&t));
 s.st_mode=S_IFREG|0600;assert(!source_file(&s,true,"test",&t));
 s.st_mode=S_IFREG|0660;s.st_gid=1000;assert(source_file(&s,true,"test",&t));
 s.st_gid=123;assert(!source_file(&s,true,"test",&t));
 s.st_gid=65534;s.st_mode=S_IFREG|0666;assert(!source_file(&s,true,"test",&t));
 s.st_mode=S_IFREG|0644;s.st_nlink=2;assert(!source_file(&s,true,"test",&t));
 puts("overflow metadata tests PASS");
}
C
cc fixture.c -o fixture && ./fixture
python - <<'PY'
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess,os
for case in ['ok','link','fifo','hard','existing','empty','oversize','exec','zero']:
 with TemporaryDirectory() as tmp:
  a,b,c=[Path(tmp)/x for x in 'abc']
  for d in [a,b,c]:d.mkdir()
  l=a/'registry';l.mkdir()
  v=a/'sns_reg_version';v.write_bytes(b'0'*11)
  f=l/'sensors_registry'
  if case=='link':f.symlink_to(v)
  elif case=='fifo':os.mkfifo(f)
  elif case!='empty':f.write_bytes(b'x')
  if case=='hard':os.link(f,l/'second')
  if case=='existing':(b/'registry').mkdir()
  if case=='oversize':v.write_bytes(b'x'*4097)
  if case=='exec':f.chmod(0o755)
  if case=='zero':v.write_bytes(b'')
  r=subprocess.run(['./host',a,b,c],capture_output=True,timeout=2)
  assert (r.returncode==0)==(case=='ok'),(case,r)
  if case=='ok':assert (b/'registry'/'sns_reg_version').read_bytes()==v.read_bytes()
  elif case!='existing':assert not (b/'registry').exists()
print('9 publication fixtures PASS')
PY
