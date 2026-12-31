#!/usr/bin/env python3
"""Flame R6: one bounded, private, read-mostly host session (Python 3.8+, adb).
Only writes: local text log, transient adb UID/session, one verified tmp probe,
GCam app launch/stop, temporary metadata watch and user-taken photo.
"""
import datetime as dt
import hashlib, os, re, shutil, subprocess, sys, threading, time, uuid
from pathlib import Path

HERE=Path(__file__).resolve().parent
PKG="com.google.android.GoogleCamera"
SSC6_HASH='1cc87e756abe3b32de4826333f2cf770f8b6df2d3472d5935d533b6de2338037'
PROBE_HASH="675ee565953de65928aee594c28b39baca17e7b8ed51dc91cb7d8deeadb76050"
RX_CAMERA=r"Number of (camera|normal)|CONNECT|DISCONNECT|device.*closed|client package|active camera|Camera3 device|stream [0-9]|format|[0-9]+x[0-9]+|frames (received|captured)|in-flight|error trace|status:"
SOURCES="/vendor/bin/flame_sscrpcd /vendor/bin/flame_ssc_gate /vendor/bin/flame_sensor_seed /vendor/lib64/libflame_chre_sdsp.so /vendor/etc/init/vendor.sensors.sscrpcd.rc /vendor/etc/init/flame-sensor-seed.rc /vendor/etc/selinux/vendor_property_contexts /vendor/lib64/hw/camera.msmnile.so /vendor/lib64/libcamera.so /vendor/lib64/libdrm.so /vendor/lib64/egl/libEGL*.so"
def now(): return time.monotonic()
class Buf:
    def __init__(self,n): self.n=n;self.front=bytearray();self.back=bytearray();self.total=0;self.lock=threading.Lock()
    def put(self,b):
        with self.lock:
            self.total+=len(b); take=min(len(b),self.n//2-len(self.front));self.front.extend(b[:take]);self.back.extend(b[take:])
            if len(self.back)>self.n-self.n//2: del self.back[:len(self.back)-(self.n-self.n//2)]
    def data(self):
        with self.lock:
            drop=self.total-len(self.front)-len(self.back)
            return bytes(self.front)+(b'\n[... '+str(drop).encode()+b' bytes omitted ...]\n' if drop else b'')+bytes(self.back)
class Job:
    def __init__(self,args,cap):
        env=os.environ.copy();env.pop('ANDROID_SERIAL',None)
        self.buf=Buf(cap); self.p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        def pump():
            try:
                with self.p.stdout as f:
                    while True:
                        b=f.read1(8192)
                        if not b:break
                        self.buf.put(b)
            except (OSError,ValueError):pass
        self.t=threading.Thread(target=pump,daemon=True);self.t.start()
    def end(self,sec,stop=False):
        expired=False
        try:
            if stop and self.p.poll() is None:self.p.kill()
            self.p.wait(timeout=max(.02,sec))
        except subprocess.TimeoutExpired:
            expired=True
            try:self.p.kill()
            except OSError:pass
            try:self.p.wait(timeout=.4)
            except subprocess.TimeoutExpired:pass
        self.t.join(.3)
        return (-997 if expired else self.p.returncode if self.p.returncode is not None else -996), self.buf.data().decode('utf-8','replace').strip()
def trim_trace(txt,captured):
    # Keep only GCam (including its tombstoned reporter), camera/DRM tags & intentional cap markers.
    ls=txt.splitlines();pids=set(captured);reporters=set()
    for s in ls:
        h=re.match(r'^\S+\s+\S+\s+(\d+)\s+\d+\s+\w\s+',s)
        m=re.search(r'pid:\s*(\d+),[^\n]*>>> com\.google\.android\.GoogleCamera <<<',s)
        if h and m:reporters.add(h.group(1));pids.add(m.group(1))
        m=re.search(r'Fatal signal .*?pid (\d+) \((?:id\.GoogleCamera|com\.google\.android\.GoogleCamera)\)',s)
        if m:pids.add(m.group(1))
        m=re.search(r'am_proc_start\s*:\s*\[\d+,(\d+),\d+,com\.google\.android\.GoogleCamera,',s)
        if m:pids.add(m.group(1))
    keep=[];aborted=set()
    for s in ls:
        m=re.match(r'^\S+\s+\S+\s+(\d+)\s+\d+\s+(\w)\s+([^:]+)\s*:',s)
        if not m:
            if 'bytes omitted' in s:keep.append(s)
            continue
        pid,level,tag=m.group(1),m.group(2),m.group(3).strip()
        if pid in pids and level=='F' and tag=='HWUI' and 'EGL_NOT_INITIALIZED' in s:aborted.add(pid)
        if pid in pids or pid in reporters or PKG in s or tag in ('FlameDRM','CameraService','Camera3-Device','CameraDeviceClient','CameraProviderManager','FlamePostProcessor','libcamera'):keep.append(s)
    return 'gcam_pids='+','.join(sorted(pids))+' confirmed_app_pid_hwui_egl_fatal='+(','.join(sorted(aborted)) or 'not_seen')+'\n'+'\n'.join(keep)
def run():
    os.chdir(HERE); start=now(); hard=start+165;work=hard-20;cleanup=False
    logfile=HERE/('Flame-R6-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.txt')
    output=logfile.open('x',encoding='utf-8',buffering=1)
    def rec(s):output.write(str(s).strip()+'\n');output.flush()
    def say(s):print(s,flush=True);rec(s)
    def left():return max(0.,(hard if cleanup else work)-now())
    def pause(n):time.sleep(min(n,left()))
    dirs=[HERE,HERE.parent,HERE.parent.parent]
    adb=next((str(p/'adb.exe') for p in dirs if (p/'adb.exe').is_file()),None) or shutil.which('adb.exe') or shutil.which('adb')
    sel=['-d'];code=0; orig='';changed=False;remote='';watch=False;trace=None;drmtrace=None;pids=set();user=''
    def do(label,argv,secs=5,cap=12000,hide=False):
        remain=left();rec('--- %s @%.3fs ---'%(label,now()-start))
        if remain<.06:rec('SKIP: overall time budget');return -998,''
        j=Job([adb]+sel+argv,cap);status,s=j.end(min(remain,secs));rec('status=%d bytes_received=%d limit=%d'%(status,j.buf.total,cap))
        if s and not hide:rec(s)
        return status,s
    def sh(label,cmd,*opts):return do(label,['shell',cmd],*opts)
    def uid():return sh('adbd uid','id -u',3,200)[1]
    def switch(want):
        # Return true only after checking effective uid; the host client, transport & poll are separately bounded.
        act='root' if want=='0' else 'unroot';oldtime=now()
        c,_=do('adbd '+act,[act],4,1000)
        if c!=0:return False
        until=min(now()+13,hard if cleanup else work)
        while now()<until:
            pause(.35);remaining=max(.05,until-now())
            c,_=do('wait-for-device',['wait-for-device'],min(3,remaining),200)
            if not c and sh('new adbd uid','id -u',min(2,max(.05,until-now())),200)[1]==want:return True
        return False
    def cam(stage):
        _,p=sh('GCam pid '+stage,'pidof '+PKG,2,120);pids.update(x for x in p.split() if x.isdigit())
        for pid in p.split()[:2]:
            if pid.isdigit():sh('app loaded graphics libraries '+stage,"grep -E 'libdrm|libgallium|libEGL_mesa|mapper.minigbm' /proc/"+pid+'/maps | head -30',2,3800)
        sh('camera service '+stage,"dumpsys -t 3 media.camera | grep -Ei '%s' | head -110"%RX_CAMERA,5,14000)
        if watch:sh('metadata '+stage,'cmd media.camera watch dump | tail -170',3,17000)
    def media(stage,epoch):
        where="date_added >= %s AND owner_package_name='%s' AND mime_type='image/jpeg'"%(epoch,PKG)
        sh('new owner-scoped MediaStore JPEG '+stage,'content query --user '+user+' --uri content://media/external/images/media --projection _id:mime_type:_size:width:height:is_pending --where "'+where+'" 2>&1 | head -15',4,2600)
    def launch(stage):sh(stage,'am start -W --user %s -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p %s'%(user,PKG),10,1400)
    try:
        say('R6: keep phone unlocked. No flash; stage output saved continuously.')
        if not adb:raise ValueError('adb missing. Put this package in or directly below platform-tools.')
        c,s=do('single authorized USB target',['get-serialno'],4,150,True)
        if c or not re.fullmatch(r'[A-Za-z0-9_.:-]+',s):raise ValueError('Connect exactly one USB phone and authorize ADB.')
        sel=['-s',s]
        if sh('product','getprop ro.product.vendor.device')[1]!='flame' or sh('slot','getprop ro.boot.slot_suffix')[1]!='_b':raise ValueError('Expected Pixel 4 flame, booted on B.')
        if sh('SELinux','getenforce')[1]!='Enforcing':raise ValueError('Expected Enforcing; no test performed.')
        orig=uid()
        if orig not in ('0','2000'):raise ValueError('Unknown adb identity.')
        isroot=orig=='0'
        if not isroot:changed=True;isroot=switch('0')
        if not isroot:rec('Privileged reads unavailable: absence does not imply component failure.')
        sh('kernel, services, SSC status/SUID/events/transport diagnostics',"uname -r; cat /proc/uptime; getprop | grep -Ei 'vendor.flame.sensor|ro.boottime.*(sensors|ssc|flame-sensor)|init.svc.*(ssc|sensors|flame-audio)'")
        sh('vendor fingerprints','sha256sum '+SOURCES,5,8000)
        sh('retained SSC boot records; missing logs may have rotated',"logcat -b main -b system -b events -b crash -d -v threadtime | grep -Ei 'FlameSscReady|FlameSensorListener|\\[factory\\]|\\[ssc_conn\\]|\\[hal\\]|registry sensor not ready|HalProxy|QCCI|sensors.ssc.so|suid lookup' | tail -280",6,44000)
        sh('kernel SSC/DRM/camera first 50 + latest 170',"dmesg | grep -Ei 'flame.sensor|flame_ssc|fastrpc|sdsp|slpi|camss|imx363|avc:.*(sensor|camera|ssc|render|dri)' | awk 'NR<=50{print} {a[NR%170]=$0} END{for(i=(NR>220?NR-169:51);i<=NR;i++)print a[i%170]}'",5,41000)
        sh('mount types/flags/labels, no physical calibration contents','cat /proc/self/mountinfo | grep -E " /mnt/vendor/(flame-persist-ro|persist|flame-sensor-stage) " | cut -d" " -f4-6; ls -ldnZ /mnt /mnt/vendor /mnt/vendor/flame-persist-ro /mnt/vendor/persist/sensors/registry/registry /dev/fastrpc-sdsp')
        sh('SOC, DSP, HAL config and registration','for p in soc_id hw_platform platform_subtype platform_subtype_id platform_version revision; do echo "$p"; cat "/sys/devices/soc0/$p"; done; for p in /sys/class/remoteproc/remoteproc*; do cat "$p/name" "$p/state"; done; cat /vendor/etc/sensors/hals.conf; if test -r /odm/etc/sensors/hals.conf; then cat /odm/etc/sensors/hals.conf; fi; lshal -i | grep -E "android.hardware.sensors@" | head -16',6,9000)
        sh('DRM device/driver; audio passive presence only','ls -ldZ /dev/dri /dev/dri/card* /dev/dri/renderD* /sys/class/drm /sys/dev/char/226:*; for p in /sys/class/drm/renderD*/device; do readlink -f "$p"; readlink -f "$p/driver"; done; getprop ro.hardware.egl; getprop ro.hardware.vulkan; getprop debug.hwui.renderer; cat /proc/asound/cards')
        if uid()!='2000':
            changed=True
            if not switch('2000'):raise ValueError('Cannot verify ordinary adb shell; no functional tests run.')
        if orig=='2000':changed=False
        sh('framework sensor inventory','dumpsys -t 4 sensorservice | head -160',5,24000)
        probe=HERE/'motion'
        if not probe.is_file() or hashlib.sha256(probe.read_bytes()).hexdigest()!=PROBE_HASH:raise ValueError('Wrong motion probe; stop.')
        remote='/data/local/tmp/flame-r6-motion-'+uuid.uuid4().hex
        if do('stage verified probe',['push',str(probe),remote],7,500)[0]==0 and sh('mark temporary probe executable','chmod 700 '+remote,3,500)[0]==0:
            say('For 10 seconds gently rotate the phone; cover and uncover the top sensor twice in each five-second window.')
            c,m=sh('two fresh ordinary-shell subscriptions',remote,35,24000)
            v=re.search(r'(?m)^motion_core_both_passes=\d+ physical6_both_passes=\d+',m)
            say(v.group(0) if v else 'Sensor probe incomplete; camera phase still runs.')
        if sh('delete own temporary probe','rm -f '+remote,3,400)[0]==0:remote=''
        # Independent direct SSC comparison. It self-gates on boot_completed, opt-in and listener.
        # Never elevate for this test, and never interpret declined QRTR as a broken physical sensor.
        extra=HERE/'capture6'
        if remote:rec('Direct SSC probe skipped: first temp probe cleanup not confirmed.')
        elif left()<58:rec('Direct SSC probe skipped: reserve time for Google Camera.')
        elif not extra.is_file():rec('Direct SSC probe not packaged.')
        elif hashlib.sha256(extra.read_bytes()).hexdigest()!=SSC6_HASH:rec('Direct SSC skipped: wrong binary hash.')
        else:
            remote='/data/local/tmp/flame-r6-ssc-'+uuid.uuid4().hex
            if do('stage verified direct SSC probe',['push',str(extra),remote],6,640)[0]==0 and sh('mark temporary SSC probe executable','chmod 700 '+remote,3,500)[0]==0:
                say('For the direct SSC cross-check keep gently rotating the phone and covering/uncovering the top for up to 10 seconds.')
                sc,ss=sh('direct SSC six independent subsystems (ordinary shell; code 3 is unavailable)',remote,20,12000)
                rec('Direct SSC and Android event subscriptions are independent; do not substitute one for the other.')
            if sh('delete own temporary direct probe','rm -f '+remote,3,500)[0]==0:remote=''
        user=sh('Android user','am get-current-user',3,140)[1]
        if not re.fullmatch(r'\d+',user):raise ValueError('Cannot identify current user.')
        if 'package:' not in sh('stock GCam','pm path --user '+user+' '+PKG,3,1600)[1]:raise ValueError('Stock Google Camera absent. No substitute installed.')
        sh('GCam version & grants',"dumpsys package "+PKG+" | grep -E 'versionName|versionCode|android.permission.(CAMERA|RECORD_AUDIO)' | head -14",4,2200)
        epoch=sh('device epoch; only photos added starting now','date +%s',3,200)[1]
        if not re.fullmatch(r'\d{9,12}',epoch):raise ValueError('Unexpected device epoch.')
        media('before',epoch)
        tags='FlameDRM:V HWUI:V libEGL:V MESA:V Mesa:V EGL:V GraphicsEnvironment:V linker:W CameraService:V Camera3-Device:V CameraDeviceClient:V CameraProviderManager:V CameraManagerGlobal:V FlamePostProcessor:V libcamera:V AndroidRuntime:E DEBUG:F libc:F am_crash:I am_proc_start:I am_proc_died:I *:S'.split()
        drmtrace=Job([adb]+sel+['logcat','-T','1','-v','threadtime','-b','main','-b','system','-e','FlameDRM class index','-m','160'],20000)
        trace=Job([adb]+sel+['logcat','-T','1','-v','threadtime','-b','main','-b','system','-b','events','-b','crash']+tags,196608)
        c,s=sh('metadata watch start','cmd media.camera watch start -m android.control.aeState,android.control.afState,android.sensor.timestamp -c '+PKG,3,1500)
        watch=c==0 and 'watch' in s.lower() and not re.search('error|denied|unknown|already',s,re.I)
        say('Google Camera: take one rear picture now, open it to check it, then return. No PC input required.')
        launch('GCam launch');cam('launch');pause(6);cam('preview')
        rec('--- first scoped live segment (partial checkpoint) ---');rec(trim_trace(trace.buf.data().decode('utf-8','replace'),pids)[:20000])
        pause(12);media('after',epoch);cam('after-photo')
        if left()<16:rec('SKIP force-stop/reopen: insufficient reserved time')
        else:
            say('Reopening Google Camera for the second-launch test.')
            sh('stop only the selected test app','am force-stop --user '+user+' '+PKG,3,900);launch('GCam reopen');pause(3);cam('reopen')
        sh('GCam-only exit reasons','dumpsys activity exit-info '+PKG+' | head -52',4,5500)
        rec('Human preview, opening the saved image and second-launch viewfinder are not auto-verified. No photos or calibration copied.')
    except (OSError,RuntimeError,ValueError,KeyboardInterrupt) as e:
        code=1;say('ERROR: '+str(e))
    finally:
        cleanup=True
        if trace:
            try:
                _,s=trace.end(.2,stop=True);rec('--- scoped live trace; received=%d; cap=196608 ---'%trace.buf.total);rec(trim_trace(s,pids))
            except (OSError,ValueError) as e:rec('trace cleanup: '+str(e))
        if drmtrace:
            try:
                _,s=drmtrace.end(.2,stop=True);rec('--- tag-independent FlameDRM syslog; no matched line is not proof ---');rec(s)
            except (OSError,ValueError) as e:rec('DRM trace cleanup: '+str(e))
        if watch:
            try:sh('stop owned metadata watch','cmd media.camera watch stop',3,700)
            except OSError as e:rec('watch cleanup: '+str(e))
        if remote:
            try:sh('remove temporary probe','rm -f '+remote,3,500)
            except OSError as e:rec('probe cleanup: '+str(e))
        if changed:
            try:restored=uid()==orig or switch(orig)
            except OSError:restored=False
            if not restored:code=2;say('WARNING: adbd original uid '+orig+' was not confirmed restored.')
        say('END rc=%d elapsed=%.1fs. A completed capture is NOT hardware acceptance.'%(code,now()-start));output.close();print('Log:',logfile,flush=True)
    return code
if __name__=='__main__':sys.exit(run())

