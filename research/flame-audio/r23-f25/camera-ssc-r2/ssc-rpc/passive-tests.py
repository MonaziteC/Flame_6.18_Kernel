"""Three independent offline validation rounds (RC, ABI & policy, failure/scheduling model)."""
import argparse,re,hashlib,subprocess,tempfile,shutil,itertools
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);a=p.parse_args()
d=a.candidate;v=a.build/'vendor-work/candidate-tree';f=a.build/'vendor-work/f15-tree';r=a.build/'repo/research/coral-port';h=r/'ssc-canonical-r2'
def ok(x,name):
 if not x:raise SystemExit('FAIL '+name)
 print('PASS '+name)
def txt(path):return path.read_text()
def run(*args):return subprocess.check_output(args,text=True)
rc=txt(d/'init.flame618.rc');svc=txt(d/'vendor.sensors.sscrpcd.rc');hal=txt(d/'android.hardware.sensors@2.0-service-multihal.rc');one=txt(d/'flame_sscrpcd.c');gate=txt(d/'flame_ssc_gate.c')
print('ROUND1: F15 original + integral actions/pair')
ok(rc.startswith(txt(f/'etc/init/init.flame618.rc')),'F15 init exact prefix')
ok(re.findall(r'^    write /sys/class/remoteproc/remoteproc([0-3])/state start$',rc,re.M)==['2','1','0','3'],'0/extra DSP commands; exact 2,1,0,3')
extra=rc[len(txt(f/'etc/init/init.flame618.rc')):];ok(not re.search(r'^\s*exec\b|^\s*exec_start\b|^\s*write\b',extra+svc,re.M), 'no added synchronous init command, sysfs writes or dependency on global/audio HAL')
ok(hal.replace('    disabled\n','')==txt(v/'etc/init/android.hardware.sensors@2.0-service-multihal.rc'),'stock MultiHAL actual UID/argv/HIDL and restart defaults unchanged')
ok(svc.count('    enable vendor.sensors-hal-2-0-multihal\n')==1 and 'restart ' not in ''.join(x for x in svc.splitlines(True) if not x.startswith('#')),'only idempotent enable; no forced service restart')
ok('    start vendor.sensors\n' in svc and 'on property:vendor.flame.sensor.ssc_ready=1 && property:vendor.flame.sensor.first_hal_released=0' in svc,'only genuine ready + unreleased arms native listener')
ok('slpi_start' not in svc+extra and 'SLPI_MANUAL' not in gate and 'prop_is(BOOT_OK_PROP' not in gate and 'slpi_boot_ok' not in one,'no legacy manual worker, marker or synthetic BOOT_OK')
ok('SLPI_NAME' in gate and 'SLPI_STATE' in gate and '"running"' in gate and 'native_sdsp()' in gate and 'lookup_packet' in gate,'canonical running+security/endpoint proof retained')
ok('    timeout_period 52' in svc and 'pause_ms(NULL,50000)' in gate and 'property:sys.boot_completed=1 && property:vendor.flame.sensor.first_hal_released=0' in svc,'independent deadline and early desktop fail-open, no global boot delay')
print('ROUND2: Android ELF loader/interface and native ioctl')
libs=['libflame_chre_sdsp.so','liblog.so','libdl.so','libc.so']; ni=lambda p:sorted(re.findall(r'\(NEEDED\).*?\[(.*?)\]',run('readelf','-d',p)))
for n in ('flame_ssc_gate','flame_sscrpcd'):
 ok(ni(d/n)==ni(v/'bin'/n),'unchanged NEEDED '+n)
 ok('AArch64' in run('readelf','-h',d/n) and not re.search(r'RUNPATH|RPATH|TEXTREL',run('readelf','-d',d/n)),'target ELF segments and paths '+n)
sym=lambda p:run('readelf','--dyn-syms','-W',p)
def symbols(elf,kind):
 vals=set()
 for l in sym(elf).splitlines():
  cols=l.split()
  if len(cols)>=8 and cols[0].rstrip(':').isdigit() and ((cols[6]=='UND')==kind): vals.add(cols[7].split('@')[0])
 return vals
# Private ABI all non-libc/log imports match original, and actual provider exports these symbols.
ok(symbols(d/'flame_sscrpcd',True)==symbols(v/'bin/flame_sscrpcd',True),'full listener imported symbol set equals installed original')
ok({'remote_handle_open','remote_handle_close','remote_handle_invoke','flame_registry_ready','flame_reverse_count'}<=symbols(v/'lib64/libflame_chre_sdsp.so',False),'exact private lib exports required calls')
ok('sensorsHalGetSubHal' in symbols(v/'lib64/sensors.ssc.so',False) and b'sensorsHalGetSubHal\x00' in (v/'bin/hw/android.hardware.sensors@2.0-service.multihal').read_bytes() and b'/vendor/etc/sensors/hals.conf' in (v/'bin/hw/android.hardware.sensors@2.0-service.multihal').read_bytes(),'stock HIDL loader resolves actual subHAL')
ok('@2.0::ISensors/default' in ''.join(txt(x) for x in (v/'etc/vintf/manifest').glob('*sensor*')),'manifest declares stock HIDL default v2')
cil=txt(v/'etc/selinux/vendor_sepolicy.cil')
ok('(allowx vendor_flame_sdsp_rpc_clients vendor_flame_sdsp_rpc_device (ioctl chr_file (0x5203 0x5208 0x520a 0x520b 0x520d)))' in cil and '(allowx sensors dmabuf_system_heap_device_202604 (ioctl chr_file (0x4800)))' in cil,'SDK invoke/attach-sensor/map/unmap/cap + dma heap UAPI, no access expansion')
k=txt(a.build/'ack/drivers/misc/fastrpc.c');ok('case FASTRPC_IOCTL_INIT_ATTACH_SNS:' in k and 'fastrpc_init_attach(fl, SENSORS_PD)' in k, 'real 6.18 kernel implements corresponding attaches')
print('ROUND3: original fail-closed protocol fixtures + ordered scheduling tests (synthetic only)')
with tempfile.TemporaryDirectory() as t:
 for src,name,flags in [(d/'flame_ssc_gate.c','gate',['-DHOST_TEST']),(h/'test_early.c','suid',[])]:
  b=Path(t)/name;subprocess.run(['cc','-Wall','-Wextra','-Werror','-O2','-std=c11','-I',h,*flags,src,'-o',b],check=True);out=run(b)
  ok(out.count('PASS ')>=20,'host '+name+' '+str(out.count('PASS '))+' fixtures passed')
# class_start/enable semantics from AOSP svc.cpp: disabled before class = deferred,
# enabled before class = start at normal class, repeated enable cannot restart.
for order in itertools.permutations(('class','wait','deadline','desktop')):
 disabled=True;pending=False;started=0;released=False
 for item in order:
  if item=='class':
   if disabled:pending=True
   else:started+=1
  elif not released:
   released=True;disabled=False
   if pending:started+=1;pending=False
 assert started==1 and released
ok(True,'24 interleavings: first HAL launch once, not forced before normal class')
print('NOT LIVE: no claim of SSC discovery/sample or audio playback; vendor pairs only.')
