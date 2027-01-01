#!/usr/bin/env python3
"""Real /bin/sh evaluation of exact generated dispatch with isolated mock state.
No ADB, no actual probe execution, immutable actual ELF/KO bytes rehashed locally.
"""
import pathlib as P, subprocess as sp, tempfile, shutil, os, re, hashlib, argparse
here=P.Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--kit',required=True,type=P.Path)
parser.add_argument('--vmlinux',required=True,type=P.Path)
opts=parser.parse_args();kit=opts.kit;elf=opts.vmlinux
boot='00000000-1111-4222-8333-444444444444'
first=(here/'first.shell').read_text();second=(here/'second.shell').read_text()
with tempfile.TemporaryDirectory(prefix='encoder-r16-synthetic-',dir=here) as d:
 root=P.Path(d); bin=root/'bin';bin.mkdir()
 def f(rel,content,mode=0o644):
  x=root/rel;x.parent.mkdir(parents=True,exist_ok=True);x.write_text(content);x.chmod(mode);return x
 props={'ro.product.vendor.device':'flame','ro.hardware':'sm8150','ro.boot.slot_suffix':'_b','sys.boot_completed':'1','vendor.flame.venus.public.enable':'0','vendor.flame.venus.public.decision':'pending'}
 for n,v in props.items():f('props/'+n,v+'\n')
 f('proc/sys/kernel/random/boot_id',boot+'\n')
 f('proc/1234/stat',' '.join(['1234','(system_server)','S']+['0']*18+['5678','0'])+'\n')
 for name in ('flame_venus_gate','venus_core','venus_dec','venus_enc'):(root/'sys/module'/name).mkdir(parents=True)
 def sysval(name,value):f('sys/'+name,value+'\n')
 sysval('module/flame_venus_gate/parameters/result','GREADY')
 for name,value in [('flame_sm8150_decode','Y'),('flame_sm8150_qtbl','456'),('flame_sm8150_encode','Y')]:sysval('module/venus_core/parameters/'+name,value)
 sysval('module/venus_enc/parameters/flame_native_encode','Y')
 fw='bus/platform/devices/aa00000.video-codec/flame_encoder_fw'
 sysval(fw,'valid=1 raw=0x2002 admitted=0x2002 optin=1 ready=1')
 hfi='bus/platform/devices/aa00000.video-codec/flame_status'
 sysval(hfi,'HFI_READY_UNVERIFIED_FRAME profile=456')
 sysval('class/video4linux/video17/name','qcom-venus-encoder')
 dev=(root/'sys/class/video4linux/video17/device');target=root/'sys/bus/platform/devices/aa00000.video-codec';dev.symlink_to(target)
 # Read exact linked R16 ELF notes, not fabricated values; no device.
 m=re.search(r'(?m)^\s*\[\s*\d+\]\s+\.notes\s+NOTE\s+[a-f0-9]+\s+([a-f0-9]+)\s+([a-f0-9]+)',sp.check_output(['readelf','-WS',str(elf)],text=True));assert m
 with elf.open('rb') as q:q.seek(int(m[1],16));notes=q.read(int(m[2],16))
 assert hashlib.sha256(notes).hexdigest()=='0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645'
 n=root/'sys/kernel/notes';n.parent.mkdir(parents=True);n.write_bytes(notes)
 stage=root/'data/local/tmp'/('flame-venus-r16-stage-'+boot+'-'+'a'*32);stage.mkdir(parents=True);stage.chmod(0o700)
 gate=root/'data/local/tmp'/('flame-venus-r16-'+boot);gate.mkdir();gate.chmod(0o700)
 marker=root/'data/local/tmp'/('flame-r16-encoder-'+boot)
 for p in (kit/'modules').glob('*.ko'):shutil.copyfile(p,stage/p.name);(stage/p.name).chmod(0o400)
 shutil.copyfile(kit/'Venus/flame_native_encode_probe',stage/'flame_native_encode_probe');(stage/'flame_native_encode_probe').chmod(0o700)
 mock=f('mock-probe','#!/bin/sh\nprintf "%s\\n" "$*" >> "$MOCK_ROOT/calls"\nexit 0\n',0o700)
 for name,body in {
  'getprop':'cat "$MOCK_ROOT/props/$1"',
  'id':'echo ${MOCK_UID:-0}',
  'getenforce':'echo ${MOCK_ENFORCE:-Enforcing}',
  'uname':'echo ${MOCK_RELEASE:-6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint}',
  'pidof':'echo ${MOCK_PID:-1234}',
  'dumpsys':'case "$1" in power) echo "mWakefulness=${MOCK_WAKE:-Awake}"; echo "mWakefulnessChanging=${MOCK_CHANGING:-false}"; [ -z "$MOCK_CONFLICT" ] || echo "mWakefulnessRaw=Asleep";; window) echo "inputRestricted=${MOCK_LOCK:-false}";; *) exit 1;;esac',
  # Host UID may be nonroot; mock only device owner, use real permissions.
  'stat':'if [ "$1" != -c ] || [ "$2" != "%u:%a" ]; then exit 2; fi; echo "0:$(/usr/bin/stat -c %a "$3")"'
 }.items():f('bin/'+name,'#!/bin/sh\n'+body+'\n',0o700)
 env=dict(os.environ,PATH=str(bin)+':'+os.environ['PATH'],MOCK_ROOT=str(root))
 def command(src):
  # Only rewrite synthetic device paths; replace the final hardware executable
  # call with a logging stub. File/hash checks remain actual local guard logic.
  src=re.sub(r'/(?:proc|sys|data/local/tmp)/',lambda m:str(root)+m.group(0),src)
  src=src.replace('/dev/video17','/dev/null')
  needle=str(stage/'flame_native_encode_probe')+' --reviewed-native'
  assert src.count(needle)==1
  return src.replace(needle,str(mock)+' --reviewed-native')
 def invoke(src,extra=None):
  return sp.run(['/bin/sh','-c',command(src)],env=env| (extra or {}),capture_output=True,text=True)
 def rejected(label,src=first,envset=None):
  old=(root/'calls').read_text() if (root/'calls').exists() else ''
  r=invoke(src,envset)
  assert r.returncode!=0, (label,r.stdout,r.stderr)
  assert ((root/'calls').read_text() if (root/'calls').exists() else '') == old
  assert not marker.exists(), label
  print('PASS reject',label)
 for label,x in [('locked',{'MOCK_LOCK':'true'}),('sleeping',{'MOCK_WAKE':'Asleep'}),('changing',{'MOCK_CHANGING':'true'}),('conflicting wake',{'MOCK_CONFLICT':'1'}),('wrong kernel',{'MOCK_RELEASE':'wrong'}),('wrong PID',{'MOCK_PID':'1235'}),('nonroot',{'MOCK_UID':'2000'}),('nonenforcing',{'MOCK_ENFORCE':'Permissive'})]:rejected(label,envset=x)
 for name,bad in [('sys/'+fw,'valid=1 raw=0x2 admitted=0x2 optin=1 ready=1'),('sys/'+hfi,'FAILED_QUARANTINED'),('sys/module/flame_venus_gate/parameters/result','GFAIL_STOP'),('props/vendor.flame.venus.public.enable','1'),('props/vendor.flame.venus.public.decision','ready:video16:123:123'),('props/ro.boot.slot_suffix','_a'),('props/ro.hardware','bad')]:
  q=root/name;old=q.read_text();q.write_text(bad+'\n');rejected(name);q.write_text(old)
 n.write_bytes(b'wrong');rejected('kernel notes tamper');n.write_bytes(notes)
 stage.chmod(0o755);rejected('stage mode');stage.chmod(0o700)
 gate.chmod(0o755);rejected('gate marker mode');gate.chmod(0o700)
 ko=stage/'venus-enc.ko';ko.chmod(0o600);rejected('module mode');ko.chmod(0o400)
 ko.chmod(0o600);old=ko.read_bytes();ko.write_bytes(old+b'x');ko.chmod(0o400);rejected('module tamper');ko.chmod(0o600);ko.write_bytes(old);ko.chmod(0o400)
 dev.unlink();dev.symlink_to(root/'sys/bus/platform/devices');rejected('wrong physical encoder parent');dev.unlink();dev.symlink_to(target)
 r=invoke(first);assert r.returncode==0,(r.stdout,r.stderr,command(first));assert (marker/'avc-640x480').is_dir()
 r=invoke(second);assert r.returncode==0,(r.stdout,r.stderr);assert (marker/'hevc-1280x720').is_dir()
 assert len((root/'calls').read_text().splitlines())==2
 assert invoke(first).returncode!=0 and invoke(second).returncode!=0
 assert len((root/'calls').read_text().splitlines())==2
 print('PASS real shell two unique admitted tuple marker dispatches; duplicates blocked, exact linked bytes verified, no actual probe executed.')
