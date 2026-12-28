from pathlib import Path
import sys
for prefix in ['Prepare-PersistReadOnly','Test-AudioNormal']:
 p=Path(sys.argv[1])/(prefix+'-R21.ps1')
 s=p.read_bytes()
 assert s.count(b'storage=24,32 read=24')==(2 if prefix.startswith('Prepare') else 3) and b'flame=9930' not in s
 s=s.replace(b'storage=24,32 read=24',b'storage=24,32 read=24 flame=9930x21,9511x22')
 if prefix.startswith('Test'):
  for a,b in [(b'/(Flame normal cal open phase=',b'/(Flame normal Cirrus reject status_ok=[01] top_ok=[01] bottom_ok=[01]|Flame normal cal open phase='),(b'/(Flame Native init actual',b'/(Cirrus SP calibration IOCTL failure|original Cirrus native prefix rejected: -?[0-9]+|Flame Native init actual'),(b"if($native -match 'Flame Native init",b"if($native -match 'Cirrus SP calibration IOCTL failure|original Cirrus native prefix rejected|Flame Native init")]:
   assert s.count(a)==1
   s=s.replace(a,b)
 p.write_bytes(s)
