#!/usr/bin/env python3
"""Metadata only; ordinary adb shell; no camera, encoder, APK, root or reboot."""
import datetime as dt, hashlib, os, re, shutil, subprocess, sys, threading, time, uuid
from pathlib import Path
HERE=Path(__file__).resolve().parent
JAR_HASH="8accc77cd60693a6a99073d3d17a3c05fcb05d4ea93aaa80dbafbe9648824d32"
def main():
    start=time.monotonic();end=start+48;cleanup_at=end-9
    dst=HERE/('Flame-R8-Query-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.txt')
    log=dst.open('x',encoding='utf-8',buffering=1)
    def rec(s):s=str(s);log.write(s+'\n');log.flush();print(s if len(s)<=160 else s[:160]+' ...',flush=True)
    env=os.environ.copy();env.pop('ANDROID_SERIAL',None)
    adb=next((str(p/'adb.exe') for p in (HERE,HERE.parent,HERE.parent.parent) if (p/'adb.exe').is_file()),None) or shutil.which('adb.exe') or shutil.which('adb')
    sel=['-d'];remote='';before=None;after=None;code=1;cleanup=False;query_ok=False
    def do(label,args,seconds=4,cap=16000,hide=False):
        rec('--- '+label+' ---')
        remain=(end if cleanup else cleanup_at)-time.monotonic()
        if remain<.08:rec('SKIP budget');return -998,''
        p=subprocess.Popen([adb]+sel+args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        head=bytearray();tail=bytearray();total=[0];lock=threading.Lock()
        def pump():
            try:
                with p.stdout as stream:
                    while True:
                        b=stream.read1(8192)
                        if not b:break
                        with lock:
                            total[0]+=len(b);n=min(len(b),max(0,cap//2-len(head)));head.extend(b[:n]);tail.extend(b[n:])
                            if len(tail)>cap-cap//2:del tail[:len(tail)-(cap-cap//2)]
            except (OSError,ValueError):pass
        t=threading.Thread(target=pump,daemon=True);t.start()
        timeout=False
        try:p.wait(timeout=max(.05,min(remain,seconds)))
        except subprocess.TimeoutExpired:
            timeout=True
            try:p.kill()
            except OSError:pass
            try:p.wait(timeout=.5)
            except subprocess.TimeoutExpired:pass
        t.join(.4)
        with lock:
            omitted=total[0]-len(head)-len(tail);raw=bytes(head)+(b'\n[... '+str(omitted).encode()+b' bytes omitted ...]\n' if omitted else b'')+bytes(tail)
        s=raw.decode('utf-8','replace').strip();status=-997 if timeout else (p.returncode if p.returncode is not None else -996)
        rec('status=%d received=%d cap=%d'%(status,total[0],cap))
        if not hide and s:log.write(s+'\n');log.flush()
        return status,s
    def sh(label,cmd,*args):return do(label,['shell',cmd],*args)
    def state(label):
        _,s=sh(label,"printf 'boot_id='; cat /proc/sys/kernel/random/boot_id; printf 'uptime='; cat /proc/uptime; printf 'system_server_pid='; pidof system_server; printf 'boot_completed='; getprop sys.boot_completed",3,1500)
        b=re.search(r'(?m)^boot_id=([0-9a-fA-F-]{36})\s*$',s)
        u=re.search(r'(?m)^uptime=([0-9]+(?:\.[0-9]+)?)\s',s)
        p=re.search(r'(?m)^system_server_pid=(\d+)\s*$',s)
        return(b.group(1) if b else None,float(u.group(1)) if u else None,p.group(1) if p else None)
    try:
        rec('Read-only metadata. No app installed, no camera opened, no encoder created, no root/unroot or device reboot.')
        if not adb:raise ValueError('adb missing. Extract directly under platform-tools.')
        jar=HERE/'query.jar'
        if not jar.is_file() or hashlib.sha256(jar.read_bytes()).hexdigest()!=JAR_HASH:raise ValueError('Missing or wrong query.jar.')
        c,s=do('single authorized USB device',['get-serialno'],3,200,True)
        if c or not re.fullmatch(r'[A-Za-z0-9_.:-]+',s):raise ValueError('Connect one authorized USB device only.')
        sel=['-s',s]
        if sh('device','getprop ro.product.vendor.device',3,200)[1]!='flame':raise ValueError('Expected Pixel 4 flame.')
        if sh('ordinary adb identity','id -u',3,100)[1]!='2000':raise ValueError('Expected ordinary shell UID 2000. This tool never changes adbd identity.')
        rel=sh('actual running kernel','uname -r',3,300)[1]
        if not rel.endswith('-f25-r7'):raise ValueError('Expected currently running F25 R7 mainline test; no query executed.')
        if sh('mandatory SELinux state','getenforce',3,100)[1]!='Enforcing':raise ValueError('Expected SELinux Enforcing.')
        before=state('pre-query read-only process/boot markers')
        c,s=sh('bounded app_process capability','command -v timeout; command -v app_process',3,200)
        if c or not re.search(r'(?m)^\S*/timeout\s*$',s) or not re.search(r'(?m)^\S*/app_process\s*$',s):raise ValueError('Required timeout/app_process unavailable; no query opened.')
        remote='/data/local/tmp/flame_r8_query_'+uuid.uuid4().hex+'.jar'
        if do('stage verified DEX JAR only',['push',str(jar),remote],5,500)[0]!=0:raise ValueError('DEX transfer failed.')
        if sh('mark DEX immutable to shell consumers','chmod 444 '+remote,2,200)[0]!=0:raise ValueError('Could not mark DEX read-only.')
        # timeout is also inside Android so a lost USB or host timeout cannot leave unbounded queries.
        status,s=sh('public Camera2 + codec metadata only','CLASSPATH='+remote+' timeout 19 app_process /system/bin org.flame.query.Main',22,320000)
        query_ok=status==0 and 'query.end=metadata-only query completed' in s
        if not query_ok:rec('Metadata query incomplete, see exact result. No rerun initiated.')
        if status==0 and 'camera.ids=' not in s:rec('Camera input API unavailable in this shell context; codec/profile query may still be useful.')
        code=0 if query_ok else 2
    except (OSError,ValueError,RuntimeError,KeyboardInterrupt) as e:rec('ERROR: '+str(e))
    finally:
        cleanup=True
        if before is not None:
            try:after=state('post-query read-only process/boot markers')
            except OSError as e:rec('Post-query identity unavailable: '+str(e))
        if remote:
            try:
                if sh('remove only our temporary DEX','rm -f '+remote,3,300)[0]!=0:rec('Temporary DEX removal not confirmed; path above is uniquely named.')
            except OSError as e:rec('Temporary DEX removal unavailable: '+str(e))
        if before is not None and after is not None:
            b,u,pid=before;x,v,q=after
            restarted=(b and x and b!=x) or (u is not None and v is not None and v<u)
            pid_changed=bool(pid and q and pid!=q)
            if restarted:rec('BOOT MARKER CHANGED: kernel reboot/device state change observed; metadata may be incomplete.')
            elif b is not None and b==x:rec('Kernel boot ID unchanged.')
            else:rec('Kernel boot ID comparison unavailable.')
            if pid_changed:rec('system_server PID changed; framework restart is possible.')
            elif pid is not None and pid==q:rec('system_server PID unchanged.')
            else:rec('system_server PID comparison unavailable.')
        elif before is not None:rec('Post-query boot/process marker unavailable; no claim of restart stability.')
        rec('END rc=%d elapsed=%.1fs'%(code,time.monotonic()-start));log.close();print('Log:',dst,flush=True)
    return code
if __name__=='__main__':sys.exit(main())
