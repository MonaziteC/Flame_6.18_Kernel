#!/usr/bin/env python3
"""Flame R7: one bounded, private, read-mostly host session (Python 3.8+, adb).
Only writes: local text log, transient adb UID/session, one verified tmp probe,
GCam app launch/stop, temporary metadata watch and user-taken photo.
"""
import datetime as dt
import argparse
import hashlib, os, re, shutil, subprocess, sys, threading, time, uuid
from pathlib import Path
from trace_r7 import CrashKeeper, ScopedTrace, PACKAGES, PKG

HERE=Path(__file__).resolve().parent
SSC6_HASH='1cc87e756abe3b32de4826333f2cf770f8b6df2d3472d5935d533b6de2338037'
PROBE_HASH="dc28bab724659789d112b7964106f9fdeca44f91ae22ff6c774267849161d435"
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
    def __init__(self,args,cap=12000,sink=None):
        env=os.environ.copy();env.pop('ANDROID_SERIAL',None)
        self.buf=Buf(cap);self.sink=sink or self.buf;self.p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        def pump():
            try:
                with self.p.stdout as f:
                    while True:
                        b=f.read1(8192)
                        if not b:break
                        self.sink.put(b)
            except (OSError,ValueError):pass
            finally:
                if self.sink is not self.buf:self.sink.close()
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
def run():
    ap=argparse.ArgumentParser(description="One bounded Flame R7 test; no flash.")
    ap.add_argument("--direct-ssc",action="store_true",help="Optional additional SSC QRTR diagnostic under normal shell; not hardware acceptance")
    options=ap.parse_args()
    os.chdir(HERE); start=now(); hard=start+165;work=hard-20;cleanup=False
    logfile=HERE/('Flame-R7-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.txt')
    output=logfile.open('x',encoding='utf-8',buffering=1)
    def rec(s):output.write(str(s).strip()+'\n');output.flush()
    def say(s):print(s,flush=True);rec(s)
    def left():return max(0.,(hard if cleanup else work)-now())
    def pause(n):time.sleep(min(n,left()))
    dirs=[HERE,HERE.parent,HERE.parent.parent]
    adb=next((str(p/'adb.exe') for p in dirs if (p/'adb.exe').is_file()),None) or shutil.which('adb.exe') or shutil.which('adb')
    sel=['-d'];code=0;orig='';changed=False;remote='';watch=False;pids=set();user='';jobs=[];crashes=CrashKeeper();scoped=ScopedTrace();live_crash=None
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
    def stream(label,args,sink):
        if left()<.2:rec('SKIP live stream: '+label);return None
        try:
            j=Job([adb]+sel+args,sink=sink);jobs.append((label,j,sink));return j
        except (OSError,ValueError) as e:
            rec('Live stream unavailable '+label+': '+str(e));return None
    def crash_snapshot(stage):
        remain=left()
        if remain<1:rec('SKIP crash snapshot '+stage+' (budget)');return
        sink=crashes.reader('snapshot:'+stage)
        args=['logcat','-b','crash','-d','-v','threadtime','AndroidRuntime:E','DEBUG:F','libc:F','*:S']
        try:
            j=Job([adb]+sel+args,sink=sink);c,_=j.end(min(remain,3))
            rec('--- independent crash buffer '+stage+' status='+str(c)+' received='+str(sink.total)+' bytes ---')
        except (OSError,ValueError) as e:rec('Crash snapshot unavailable: '+str(e))
        if live_crash:live_crash.checkpoint()
        learned=crashes.camera_pids();pids.update(learned);scoped.note(pids)
        chunk=crashes.render()
        if chunk:rec(chunk)
    def cam(stage):
        _,p=sh('GCam pid '+stage,'pidof '+PKG,2,120);pids.update(x for x in p.split() if x.isdigit());scoped.note(pids)
        for pid in p.split()[:2]:
            if pid.isdigit():sh('app loaded graphics libraries '+stage,"grep -E 'libdrm|libgallium|libEGL_mesa|mapper.minigbm' /proc/"+pid+'/maps | head -30',2,3800)
        sh('camera service '+stage,"dumpsys -t 3 media.camera | grep -Ei '%s' | head -110"%RX_CAMERA,5,14000)
        if watch:sh('metadata '+stage,'cmd media.camera watch dump | tail -170',3,17000)
    def media(stage,epoch):
        where="date_added >= %s AND owner_package_name='%s' AND mime_type='image/jpeg'"%(epoch,PKG)
        sh('new owner-scoped MediaStore JPEG '+stage,'content query --user '+user+' --uri content://media/external/images/media --projection _id:mime_type:_size:width:height:is_pending --where "'+where+'" 2>&1 | head -15',4,2600)
    def launch(stage):return sh(stage,'am start -W --user %s -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p %s'%(user,PKG),10,2400)[1]
    def activity(stage):
        return sh('target resumed activity '+stage, "dumpsys activity activities | grep -Ei 'mResumedActivity.*(GoogleCamera|permissioncontroller)|topResumedActivity.*(GoogleCamera|permissioncontroller)' | head -8",3,1800)[1]
    try:
        say('R7: keep phone unlocked. No flash; stage output saved continuously.')
        if not adb:raise ValueError('adb missing. Put this package in or directly below platform-tools.')
        c,s=do('single authorized USB target',['get-serialno'],4,150,True)
        if c or not re.fullmatch(r'[A-Za-z0-9_.:-]+',s):raise ValueError('Connect exactly one USB phone and authorize ADB.')
        sel=['-s',s]
        if sh('product','getprop ro.product.vendor.device')[1]!='flame' or sh('slot','getprop ro.boot.slot_suffix')[1]!='_b':raise ValueError('Expected Pixel 4 flame, booted on B.')
        if sh('SELinux','getenforce')[1]!='Enforcing':raise ValueError('Expected Enforcing; no test performed.')
        actual_release=sh('actual kernel release', 'uname -r',3,300)[1]
        if not actual_release.endswith('-f25-r7'):
            rec('WARNING: this is not a verified f25-r7 kernel; results are not R7 hardware acceptance.')
        orig=uid()
        if orig not in ('0','2000'):raise ValueError('Unknown adb identity.')
        isroot=orig=='0'
        if not isroot:changed=True;isroot=switch('0')
        if not isroot:rec('Privileged reads unavailable: absence does not imply component failure.')
        sh('kernel, services, SSC status/SUID/events/transport diagnostics',"uname -r; cat /proc/uptime; getprop | grep -Ei 'vendor.flame.sensor|ro.boottime.*(sensors|ssc|flame-sensor)|init.svc.*(ssc|sensors|flame-audio)'")
        sh('vendor fingerprints','sha256sum '+SOURCES,5,8000)
        do('retained targeted SSC boot records (rotation possible)', ['logcat','-b','main','-b','system','-d','-v','threadtime','FlameSscReady:V','FlameSensorListener:V','sensors:V','sensors.ssc.so:V','SensorService:I','HalProxy:V','QCCI:V','*:S'],5,32000)
        sh('module state; no load/force or legacy retag', 'uname -r; getprop ro.hardware; getprop ro.boot.slot_suffix; cat /proc/modules; ls -ld /vendor/lib/modules /vendor_dlkm/lib/modules /odm_dlkm/lib/modules; wc -c /vendor/lib/modules/modules.load; for d in /vendor_dlkm/lib/modules /odm_dlkm/lib/modules; do if test -d "$d"; then ls "$d" | head -60; fi; done',5,18000)
        sh('module loader errors, if retained', "dmesg | grep -Ei 'version magic|vermagic|Unknown symbol|module.*(invalid|disagrees|taint|failed to load)' | tail -80",4,11000)
        sh('kernel SSC/DRM/camera first 50 + latest 170',"dmesg | grep -Ei 'flame.sensor|flame_ssc|fastrpc|sdsp|slpi|camss|imx363|avc:.*(sensor|camera|ssc|render|dri)' | awk 'NR<=50{print} {a[NR%170]=$0} END{for(i=(NR>220?NR-169:51);i<=NR;i++)print a[i%170]}'",5,41000)
        sh('mount types/flags/labels, no physical calibration contents','cat /proc/self/mountinfo | grep -E " /mnt/vendor/(flame-persist-ro|persist|flame-sensor-stage) " | cut -d" " -f4-6; ls -ldnZ /mnt /mnt/vendor /mnt/vendor/flame-persist-ro /mnt/vendor/persist/sensors/registry/registry /dev/fastrpc-sdsp')
        sh('SOC, DSP, HAL config and registration','for p in soc_id hw_platform platform_subtype platform_subtype_id platform_version revision; do echo "$p"; cat "/sys/devices/soc0/$p"; done; for p in /sys/class/remoteproc/remoteproc*; do cat "$p/name" "$p/state"; done; cat /vendor/etc/sensors/hals.conf; if test -r /odm/etc/sensors/hals.conf; then cat /odm/etc/sensors/hals.conf; fi; lshal -i | grep -E "android.hardware.sensors@" | head -16',6,9000)
        sh('DRM device/driver; audio passive presence only','ls -ldZ /dev/dri /dev/dri/card* /dev/dri/renderD* /sys/class/drm /sys/dev/char/226:*; for p in /sys/class/drm/renderD*/device; do readlink -f "$p"; readlink -f "$p/driver"; done; getprop ro.hardware.egl; getprop ro.hardware.vulkan; getprop debug.hwui.renderer; cat /proc/asound/cards')
        if uid()!='2000':
            changed=True
            if not switch('2000'):raise ValueError('Cannot verify ordinary adb shell; no functional tests run.')
        if orig=='2000':changed=False
        live_crash=crashes.reader('live')
        stream('crash independent',['logcat','-b','crash','-T','1','-v','threadtime','AndroidRuntime:E','DEBUG:F','libc:F','*:S'],live_crash)
        crash_snapshot('sensor-start history')
        sh('framework sensor inventory','dumpsys -t 4 sensorservice | head -200',5,32000)
        probe=HERE/'motion'
        if not probe.is_file() or hashlib.sha256(probe.read_bytes()).hexdigest()!=PROBE_HASH:raise ValueError('Wrong motion probe; stop.')
        remote='/data/local/tmp/flame-r7-motion-'+uuid.uuid4().hex
        if do('stage verified probe',['push',str(probe),remote],7,500)[0]==0 and sh('mark temporary probe executable','chmod 700 '+remote,3,500)[0]==0:
            say('For 10 seconds gently rotate the phone; cover and uncover the top sensor twice in each five-second window.')
            c,m=sh('two fresh ordinary-shell subscriptions',remote,35,24000)
            v=re.search(r'(?m)^motion_core_both_passes=\d+ physical6_both_passes=\d+',m)
            say(v.group(0) if v else 'Sensor probe incomplete; camera phase still runs.')
        if sh('delete own temporary probe','rm -f '+remote,3,400)[0]==0:remote=''
        # Independent direct SSC comparison. It self-gates on boot_completed, opt-in and listener.
        # Never elevate for this test, and never interpret declined QRTR as a broken physical sensor.
        extra=HERE/'capture6'
        if not options.direct_ssc:rec('Direct SSC optional diagnostic not requested; Android event probe is primary.')
        elif remote:rec('Direct SSC probe skipped: first temp probe cleanup not confirmed.')
        elif left()<83:rec('Direct SSC probe skipped: reserve time for Google Camera.')
        elif not extra.is_file():rec('Direct SSC probe not packaged.')
        elif hashlib.sha256(extra.read_bytes()).hexdigest()!=SSC6_HASH:rec('Direct SSC skipped: wrong binary hash.')
        else:
            remote='/data/local/tmp/flame-r7-ssc-'+uuid.uuid4().hex
            if do('stage verified direct SSC probe',['push',str(extra),remote],6,640)[0]==0 and sh('mark temporary SSC probe executable','chmod 700 '+remote,3,500)[0]==0:
                say('For the direct SSC cross-check keep gently rotating the phone and covering/uncovering the top for up to 10 seconds.')
                sc,ss=sh('direct SSC six independent subsystems (ordinary shell; code 3 is unavailable)',remote,20,12000)
                rec('Direct SSC exit='+str(sc)+('; transport unavailable under ordinary shell; not a sensor failure' if sc==3 else '; independent of Android subscriptions, not a replacement for them.'))
            if sh('delete own temporary direct probe','rm -f '+remote,3,500)[0]==0:remote=''
        user=sh('Android user','am get-current-user',3,140)[1]
        if not re.fullmatch(r'\d+',user):raise ValueError('Cannot identify current user.')
        if 'package:' not in sh('stock GCam','pm path --user '+user+' '+PKG,3,1600)[1]:raise ValueError('Stock Google Camera absent. No substitute installed.')
        _,uid_line=sh('GCam installed package UID / appId','cmd package list packages -U --user '+user+' '+PKG,3,2000)
        matched=re.search(r'(?m)^package:'+re.escape(PKG)+r'\s+uid:(\d+)\b',uid_line)
        if matched:
            installed_uid=int(matched[1]);app_id=installed_uid%100000
            rec('GCam package UID=%d appId=%d regular_app_range=%s'%(installed_uid,app_id,10000<=app_id<=19999))
        else:rec('GCam package UID unavailable; actual exit-info realUid remains separate evidence.')
        rec('R7 DRM can intentionally omit FlameDRM diagnostic messages; absence alone is not a graphics regression.')
        sh('GCam version & relevant permission grants',"dumpsys package "+PKG+" | grep -E 'versionName|versionCode|android.permission.(CAMERA|RECORD_AUDIO|ACCESS_FINE_LOCATION|ACCESS_COARSE_LOCATION|POST_NOTIFICATIONS)' | head -30",4,4200)
        sh('full CameraService characteristics before launch; includes actual static HAL metadata','dumpsys -t 4 media.camera',6,196608)
        epoch=sh('device epoch; only photos added starting now','date +%s',3,200)[1]
        if not re.fullmatch(r'\d{9,12}',epoch):raise ValueError('Unexpected device epoch.')
        media('before',epoch)
        tags='HWUI:V libEGL:V MESA:V Mesa:V EGL:V GraphicsEnvironment:V linker:W CameraService:V Camera3-Device:V CameraDeviceClient:V CameraProviderManager:V CameraManagerGlobal:V CameraManager:V CameraDevice:V FlamePostProcessor:V libcamera:V Camera3-OutputStream:V Camera3-Stream:V CameraHal:V CameraProvider:V *:S'.split()
        stream('camera graphics service',['logcat','-T','1','-v','threadtime','-b','main','-b','system']+tags,scoped.reader('main'))
        stream('GCam process events',['logcat','-T','1','-v','threadtime','-b','events','am_proc_start:I','am_crash:I','am_proc_died:I','am_kill:I','*:S'],scoped.reader('events'))
        stream('tag-independent FlameDRM',['logcat','-T','1','-v','threadtime','-b','main','-b','system','-e','FlameDRM class index'],scoped.reader('drm'))
        c,s=sh('metadata watch start','cmd media.camera watch start -m android.control.aeState,android.control.afState,android.sensor.timestamp -c '+PKG,3,1500)
        watch=c==0 and 'watch' in s.lower() and not re.search('error|denied|unknown|already',s,re.I)
        say('Google Camera: take one rear picture, open it to check it, then return. If there is a real permission dialog, respond on the phone.')
        first=launch('GCam launch');front=activity('launch')
        if 'permissioncontroller' in (first+front).lower():
            say('A real permission prompt is visible. Respond if desired; waiting up to 6 seconds, no automatic grants.')
            pause(6);activity('after prompt')
        cam('launch');pause(5);cam('preview');activity('preview')
        crash_snapshot('after first launch')
        pause(10);media('after',epoch);cam('after-photo')
        if left()<24:rec('SKIP force-stop/reopen: insufficient reserved time')
        else:
            say('Reopening Google Camera for the second-launch test.')
            sh('stop only the selected test app','am force-stop --user '+user+' '+PKG,3,900)
            launch('GCam reopen');pause(6);cam('reopen');activity('reopen')
            crash_snapshot('after reopen')
        for name in PACKAGES:
            sh('exit reasons '+name,"dumpsys activity exit-info "+name+" | head -65",3,7000)
        scoped.note(pids|crashes.camera_pids())
        # Stop live jobs before any possible adbd UID transition; log every stream outcome.
        for label,j,sink in jobs:
            try:
                c,_=j.end(.2,stop=True);rec('Live stream stopped '+label+' rc='+str(c)+' bytes='+str(sink.total)+' overlong_lines='+str(sink.long))
            except (OSError,ValueError) as e:rec('Live stream stop '+label+': '+str(e))
        jobs.clear()
        if watch:
            c,_=sh('stop owned metadata watch before any UID change','cmd media.camera watch stop',3,700)
            if c==0:watch=False
        # Retain the targeted new graphics AVC evidence only if there is enough time to restore adbd.
        if left()>30 and pids:
            changed=True
            if switch('0'):
                ids='|'.join(sorted(pids))
                sh('post-GCam same-PID graphics AVC', "dmesg | grep -Ei 'avc:.*(pid=("+ids+")([^0-9]|$)|comm=\"(id.GoogleCamera|Camera|RenderThread))' | grep -Ei '(dri|render|drm|gpu|mapper|gralloc)' | tail -70",4,13000)
                for pid in sorted(pids)[-3:]:
                    sh('post-GCam library map pid '+pid,"grep -E 'libdrm|libgallium|libEGL_mesa|mapper.minigbm' /proc/"+pid+"/maps | head -30",2,3800)
            else:rec('Post-GCam privileged reads unavailable; do not change SELinux.')
        else:rec('Post-GCam privileged reads skipped: no PID or reserved cleanup budget.')
        rec('Human preview, opening the saved image and second-launch viewfinder are not auto-verified. No photos or calibration copied.')
    except (OSError,RuntimeError,ValueError,KeyboardInterrupt) as e:
        code=1;say('ERROR: '+str(e))
    finally:
        cleanup=True
        for label,j,sink in jobs:
            try:
                c,_=j.end(.2,stop=True);rec('Live stream stopped '+label+' rc='+str(c)+' bytes='+str(sink.total)+' overlong_lines='+str(sink.long))
            except (OSError,ValueError) as e:rec('Live stream cleanup '+label+': '+str(e))
        if live_crash:live_crash.checkpoint()
        rec('--- independent package crash stacks; complete known blocks, separately capped ---')
        rec(crashes.render(summary=True))
        rec('--- scoped camera, graphics, process events; filtered before cap ---')
        rec(scoped.render(pids|crashes.camera_pids()))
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

