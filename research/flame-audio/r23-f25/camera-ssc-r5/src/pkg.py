from pathlib import Path as P
import os,hashlib,struct,shutil
pkg=P('pack');pkg.mkdir(exist_ok=True)
ref=P(os.environ['ROOT'])/'r5'
def get(x):return (ref/x).read_text(encoding='utf-8-sig')
def put(x,s): (pkg/x).write_text(s,encoding='utf-8-sig' if not x.endswith('cmd') else 'ascii',newline='\r\n')
def sha(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
r4=next(P('.').glob('*R4.img'));r5=next(P('.').glob('*R5.img'))
with r4.open('rb') as a,r5.open('rb') as b,(pkg/'delta.bin').open('wb') as f:
 for i in range(0,r4.stat().st_size,4096):
  x=a.read(4096); y=b.read(4096)
  if x!=y:f.write(struct.pack('<I',i)+y)
print('delta bytes',(pkg/'delta.bin').stat().st_size)
shutil.copytree(ref/'kit',pkg/'kit',dirs_exist_ok=True)
put('kit/Probe.ps1',get('kit/Probe.ps1').replace('R4','R5'))
shutil.copy('motion',pkg/'motion')
for f in ref.glob('*.cmd'):
 put(f.name[:2]+{'01':'-Flash-R5.cmd','02':'-Boot-R5.cmd','03':'-GCam-SSC.cmd','Re':'store-R4.cmd'}[f.name[:2]],get(f.name))
s=get('Flash.ps1').replace('R4','R5').replace('R3','R4').replace('[switch]$Rollback','[switch]$BuildOnly, [switch]$Rollback')
s=s.replace('524898fafab26a5fbcf1548fff0668b2542bbd44cc7f420cfd5741af43ee6020',sha(r5)).replace('5aa2e5fc932262a7a667504e23eefb4cb45d54af875715dab90ed29fc9a596cc',sha(r4))
s=s.replace('if (!(Test-Path -LiteralPath $exe -PathType Leaf))','if (!$BuildOnly -and !(Test-Path -LiteralPath $exe -PathType Leaf))')
s=s.replace('if ($Rollback) {',P('src/delta.ps1').read_text()+'\nif ($Rollback) {')
put('Flash.ps1',s)
s=get('GoogleCamera.ps1').replace('R4','R5').replace('45bf95373a8ae5192934ecc703c7bfa85e384382af07ae66cdda13bc608919b1',sha(P('motion'))).replace('four seconds','nine seconds. Rotate gently and cover/uncover the top sensor twice').replace('$remote" 10','$remote" 17')
s=s.replace("Shell 'id -u;", "Shell 'cat /proc/uptime; sha256sum /vendor/bin/flame_sscrpcd /vendor/bin/flame_ssc_gate; getprop | grep -Ei ''ro.boottime.*(flame|sensor)|init.svc.*(ssc|sensor)''; ps -AZ | grep -Ei ''sensor|ssc''; ls -ldZ /mnt /mnt/vendor /mnt/vendor/persist'\n  Shell 'id -u;")
s=s.replace('tail -70','tail -240').replace('tail -50','tail -180')
s=s[:s.index(" Shell 'dumpsys -t 5 sensorservice")] + " Shell 'dumpsys -t 6 sensorservice | head -160'\n" +s[s.index(" $pkg="):]
s=s[:s.index(" Write-Host 'Grant CAMERA")] +s[s.index(' function Start-GCam'):]
s=s[:s.index(' function Camera-State')]+P('src/capture.ps1').read_text()+s[s.index(' $result=Read-Host'):]
s=s.replace("  Shell 'cmd media.camera watch dump | tail -250'","  if($watch){Shell 'cmd media.camera watch dump | tail -250'}").replace("if($watch){Shell 'cmd media.camera watch stop'}","if($watch){Shell 'cmd media.camera watch stop';$watch=$false}")
s=s.replace("$restore=$false\ntry{","$restore=$false\nRecord 'R5 camera + SSC test started'\ntry{")
put('GoogleCamera.ps1',s)
