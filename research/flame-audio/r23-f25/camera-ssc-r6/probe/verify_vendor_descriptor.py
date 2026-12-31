from pathlib import Path
import sys,hashlib
b=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(b).hexdigest()=='7fe077332f4f350d4069d613cb906f2c6166099ed032a77f5b49b45e45cd57fa'
def vi(b,i):
 v=0
 for j in range(0,70,7):
  c=b[i];i+=1;v|=(c&127)<<j
  if c<128:return v,i
 raise ValueError()
def flds(b):
 i=0
 while i<len(b):
  try:
   x,i=vi(b,i);k=x>>3;w=x&7
   if not k:return
   if w==0:v,i=vi(b,i)
   elif w==2:n,i=vi(b,i);v=b[i:i+n];i+=n
   elif w in (1,5):n=8 if w==1 else 4;v=b[i:i+n];i+=n
   else:return
   if i>len(b):return
   yield k,v
  except IndexError:return
for name in ('sns_proximity.proto','sns_std_sensor.proto','sns_std.proto','sns_client.proto','sns_suid.proto'):
 key=bytes((10,len(name)))+name.encode();i=b.find(key);print(name,hex(i))
 if i<0:continue
 for k,rec in flds(b[i:]):
  if k not in (4,5):continue
  ff=list(flds(rec));iname=ff[0][1].decode()
  if name=='sns_std_sensor.proto' and iname not in ('sns_std_sensor_event','sns_std_sensor_config','sns_std_sensor_msgid'):continue
  if name=='sns_std.proto' and iname not in ('sns_std_request','sns_request_batch_spec'):continue
  if name=='sns_client.proto' and iname not in ('sns_client_request_msg','sns_client_event_msg'):continue
  print(iname)
  for j,field in ff[1:]:
   if j!=2:continue
   z=dict(flds(field));print(' ',z.get(1),z.get(2) if k==5 else (z.get(3),z.get(4),z.get(5),z.get(6)))

