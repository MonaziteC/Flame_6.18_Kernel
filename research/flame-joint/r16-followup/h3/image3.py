from pathlib import Path as P
import shutil,json,subprocess,hashlib,struct
def sha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
v=json.load(open('h2test/candidate-lock.json'))['vendor_payloads']
shutil.copyfile('c2.img','h3.img')
with open('chg3','w') as f:
 for p in v:
  name=P(p).name
  if name not in ['flame-public-c2.rc','media_codecs_flame_venus.xml','android.hardware.media.c2-default-service']:continue
  svc=name.endswith('service')
  x='dep/out/'+name if svc else 'service3/vendor/'+name+'.source-only'
  v[p]=sha(x)
  q=p[7:];mode,label=('0755','mediacodec_exec') if svc else ('0644','vendor_configs_file')
  print(f'rm {q}\nwrite {x} {q}\nsif {q} mode 010{mode}\nea_set {q} security.selinux "u:object_r:{label}:s0\\000"\nstat {q}',file=f)
subprocess.run(['debugfs','-w','-f','chg3','h3.img'],check=True)
subprocess.run(['e2fsck','-fn','h3.img'],check=True)
for p,h in v.items():
 o=P('vd3');o.unlink(missing_ok=True)
 subprocess.run(['debugfs','-R','dump '+p[7:]+' vd3','h3.img'],capture_output=True,check=True)
 assert sha(o)==h,p
print('checked',len(v));P('v3.json').write_text(json.dumps(v))
with open('r15.img','rb') as a,open('h3.img','rb') as b,open('f3','wb') as f,open('r3','wb') as r:
 for pos in range(0,941215744,4096):
  x,y=a.read(4096),b.read(4096)
  if x!=y:
   f.write(struct.pack('<I',pos)+y);r.write(struct.pack('<I',pos)+x)
print(sha('h3.img'))
