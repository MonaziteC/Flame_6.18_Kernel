#!/usr/bin/env python3
import os,sys
from pathlib import Path
p=Path(os.environ['R8_FIX']);p.mkdir(exist_ok=True,parents=True)
a=sys.argv[1:]
if a[:1]==['-d']:a=a[1:]
if a[:1]==['-s']:a=a[2:]
q=a[1] if a[:1]==['shell'] else ' '.join(a);mode=os.environ.get('R8_SCENE','OK')
with (p/'calls').open('a') as f:f.write(q+'\n')
if a==['get-serialno']:print('private-mock')
elif a[:1]==['shell']:
 if q=='getprop ro.product.vendor.device':print('flame')
 elif q=='id -u':print('0' if mode=='ROOT' else '2000')
 elif q=='uname -r':print('6.18.39-4k-g3dd93d5f1d92-dirty-f25-r7')
 elif q=='getenforce':print('Enforcing')
 elif q.startswith("printf 'boot_id='"):
  after=(p/'ran').exists()
  print('boot_id='+('b' if after and mode=='RESTART' else 'a')*8+'-1111-2222-3333-444444444444')
  print('uptime='+('10.0' if after and mode=='RESTART' else '122.5' if after else '120.0')+' 999.0')
  print('system_server_pid='+('77' if after and mode=='RESTART' else '1234'))
  print('boot_completed=1')
 elif q.startswith('command -v timeout'):print('/system/bin/timeout\n/system/bin/app_process')
 elif q.startswith('CLASSPATH='):
  assert 'timeout 19 app_process /system/bin org.flame.query.Main' in q
  (p/'ran').write_text('1')
  print('query.begin=public metadata only')
  print('camera.ids=[0]')
  print('codec.listType=REGULAR_CODECS=0')
  print('codec.firstHardware.video/avc=OMX.phantom.avc index=1')
  print('query.end=metadata-only query completed')

