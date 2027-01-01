#!/usr/bin/env python3
"""Render locked R13 tests from original host helpers and the actual same-build modules. Never starts ADB/fastboot."""
import argparse,hashlib,json,re,shutil,tempfile,zipfile
from pathlib import Path
from render_host import R11,ZIPS,KERNEL,h,sha,req,publish_dir,substitute
from joint_pins import ELF,CAMERA,PROOF
C2HOST='74300056a05b96f6be9f18a2c33e6cdd76530471cfe05fabc492e87b8d5cda8b'
APK='8ad9f359a223b4746efd89861bb8e80279f3e2e832579dc6d63195fb0b7e329b'
OLDPROBE='633c8df48e1f252a29c977a8387cba90878456e980176c2d04c76e0bebc35c66'
OLDK='6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus'
STOCK='research/flame-venus/f25-r12-joint-host/'
CAM='research/flame-camera/f25-r12-yuv-proof/'
SOURCES={
 STOCK+'Test-R12-Venus.ps1':'791384ac28af4cb6bd8f8f9b968343401403d3747b9372fda66b5b523cfccc0b',
 STOCK+'SensorIntegration.ps1':'8ffc6c3d990290d161335c640ab751fdd42e47d2349f459f07ef3a15135ca5e7',
 STOCK+'SensorGuard.ps1':'0729d9cb08090da5186eda29e99d0af69d8f1a0ca7d02357b2bd06690fb07420',
 CAM+'Test-R12-Camera.ps1':'3120c111d8d0033d2eaff2e17c9f28ee785161b9861c1cfba319fe4f29206d8d'}
OLD='Flame-R11/'
INHERIT=['MotionStep.ps1','motion/flame-r11-motion','Venus/Probe-Venus.ps1','Venus/venus_probe','Venus/fixture.h264','Venus/venus-firmware.sha256']
MODS=['modules/venus-core.ko','modules/venus-dec.ko','modules/flame_venus_gate.ko']
def source(repo,n):
    p=repo/n;req(p.is_file() and not p.is_symlink() and sha(p)==SOURCES[n],'wrong historical source '+n)
    return p.read_bytes().decode()
def refit(s):
    return s.replace(OLDK,KERNEL).replace('FlameR11JointHost','FlameR13JointHost').replace('R12','R13').replace('r12','r13')
def cam_script(repo,common_sha,sync):
    req(sync in ('N','Y','ABSENT'),'unreviewed camera sync mode')
    s=refit(source(repo,CAM+'Test-R12-Camera.ps1'))
    for old,new in [('__R13_CAMERA_COMMON_SHA256__',common_sha),('__R13_CAMERA_CORE_SHA256__',CAMERA),('__R13_CAMERA_SYNC_MODE__',sync),('aa68808681fd3faea2f22423925bf0647bb219c323a45a076a0411c4b1792f58',CAMERA),('5dd73a80b2ab84c6b719a92045adff0c28cb12975fa8243e7668fb252fb1ac03',APK),('pm path org.flame.yuvprobe\'',"pm path org.flame.yuvprobe.r13'"),('Flame YUV Proof（','Flame R13 YUV Proof（')]:
        s=substitute(s,old,new,1)
    where="function Verify-ProcessedApk {"
    s=substitute(s,where,where+"""
    $act=Shell 'cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p org.flame.yuvprobe.r13' 2500 2048
    $components=@($act.Out.Trim() -split '\\r?\\n'|Where-Object{$_ -cmatch '^org\\.flame\\.yuvprobe\\.r13/(?:org\\.flame\\.yuvprobe\\.r13)?\\.MainActivity$'})
    Need ($act.Code -eq 0 -and $act.DrainComplete -and $components.Count -eq 1) 'R13 diagnostic launcher component missing or ambiguous'
""",1)
    req('UNFINALIZED' in s and '__R13_' not in s and PROOF not in s,'bad camera pins')
    return s.encode()
def venus_script(repo,common_sha,can_sha):
    s=refit(source(repo,STOCK+'Test-R12-Venus.ps1'))
    for old,new in [('$Number:', '${Number}:'),('__R13_COMMON_SHA256__',common_sha),('__R13_CANDIDATE_SHA256__',can_sha),(OLDPROBE,ELF)]:
        s=substitute(s,old,new,1)
    # Keep Quote-ProcessArg strict. Fixed sysfs names are shell words with no spaces or globbing.
    s=substitute(s,'printf "mem_sleep="; cat /sys/power/mem_sleep || exit 1; printf "pm_test="; cat /sys/power/pm_test || exit 1; for n in success fail failed_freeze failed_prepare failed_suspend failed_suspend_late failed_suspend_noirq failed_resume failed_resume_early failed_resume_noirq; do printf "%s=" "$n"; cat /sys/power/suspend_stats/$n || exit 1; done; printf "slpi_crash_count="; cat /sys/devices/platform/soc/5c00000.remoteproc/flame_slpi_crash_count || exit 1','printf mem_sleep=; cat /sys/power/mem_sleep || exit 1; printf pm_test=; cat /sys/power/pm_test || exit 1; for n in success fail failed_freeze failed_prepare failed_suspend failed_suspend_late failed_suspend_noirq failed_resume failed_resume_early failed_resume_noirq; do printf %s= $n; cat /sys/power/suspend_stats/$n || exit 1; done; printf slpi_crash_count=; cat /sys/devices/platform/soc/5c00000.remoteproc/flame_slpi_crash_count || exit 1',1)
    req(KERNEL in s and s.count('Invoke-R13LocalCodec2')==1 and s.count('Gate attempt already recorded')==2 and s.count('actual_firmware_end_count')>0 and '__R13_' not in s,'missing native/ELF/lock/one-boot gates')
    return s.encode()
def checked(p,w):
    req(p.is_file() and not p.is_symlink() and sha(p)==w,'wrong component: '+p.name)
    return p.read_bytes()
def build(a):
    zpin=ZIPS['Flame-F25-R11-Joint-Codec2-Proof.zip'];req(sha(a.orig)==zpin,'wrong R11 original')
    req(not a.out.exists() and not a.out.is_symlink(),'fresh target only')
    # Do not trust an arbitrary host folder. This and final test assets are
    # checksummed by a separate ZIP reviewer before publication.
    lock=json.loads(checked(a.host/'release-lock.json',a.release_sha));common=checked(a.host/'Common.ps1',a.common_sha)
    req(lock['kernel_release']==KERNEL and lock['status']=='R13_DIAGNOSTIC_LOCKED' and lock['sources']['R11']['sha256']==R11 and a.release_sha.encode() in common,'host release not paired')
    with tempfile.TemporaryDirectory(dir=a.out.parent) as work,zipfile.ZipFile(a.orig) as z:
        dst=Path(work)/'tests';dst.mkdir();base=json.loads(z.read(OLD+'candidate-lock.json'))
        parts={};c2=checked(a.c2,C2HOST);app=checked(a.apk,APK)
        req(ELF.encode() in c2 and PROOF.encode() in c2 and b'Invoke-R13LocalCodec2' in c2,'C2 script and release disagree')
        for n in INHERIT:
            b=z.read(OLD+n);req(h(b)==base['files'][n],'original R11 payload mismatch');parts[n.replace('flame-r11-motion','flame-r13-motion')]=b
        abi=json.loads(checked(a.kernel/'evidence/r13-module-abi.json',a.abi_sha))
        req(abi['release']==KERNEL and len(abi['modules'])>=108 and abi['all_crc_records']>=5829,'wrong ABI report')
        for n in MODS:
            rows=[r for r in abi['modules'] if r['module'].split('/')[-1]==n.split('/')[-1]];req(len(rows)==1 and rows[0]['magic'].split()[0]==KERNEL,'wrong kernel mod '+n);parts[n]=checked(a.kernel/n,rows[0]['sha256'])
        # The R12 sensor observer/protocol is unchanged beyond the scoped function names.
        for n in ('SensorGuard.ps1','SensorIntegration.ps1'):parts[n]=refit(source(a.repo,STOCK+n)).encode()
        parts['Test-R13-Camera.ps1']=cam_script(a.repo,a.common_sha,a.sync)
        parts['Camera/FlameYuvProof.apk']=app;parts['C2/LocalCodec2.ps1']=c2
        rec=json.loads(checked(a.vendor/'receipt.json',a.vendor_sha));req(rec.get('target_sha256')==lock['vendor']['sha256'] and rec.get('modified_payloads')=={'/bin/flame_c2_probe':ELF,'/lib64/libcamera.so':CAMERA} and rec['native_receipt_path']==PROOF and rec['kernel_release_required']==KERNEL,'unpaired vendor receipt')
        vendor=dict(base['vendor_payloads']);req(vendor['/vendor/bin/flame_c2_probe']!=ELF,'old manifest stale');vendor.update({'/vendor/bin/flame_c2_probe':ELF,'/vendor/lib64/libcamera.so':CAMERA})
        candidate={'schema':1,'reviewed':True,'kernel_release':KERNEL,'dt_mode':'direct-disabled','profile':'456','files':{n:h(b) for n,b in sorted(parts.items())},'vendor_payloads':vendor}
        raw=(json.dumps(candidate,sort_keys=True,indent=2)+'\n').encode();req(100<len(raw)<8192,'runner lock length')
        parts['candidate-lock.json']=raw;parts['Test-R13-Venus.ps1']=venus_script(a.repo,a.common_sha,h(raw))
        for n,b in parts.items():p=dst/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b)
        publish_dir(dst,a.out)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('repo','orig','host','kernel','vendor','c2','apk','out'):p.add_argument(n,type=Path)
    for n in ('release','common','abi','vendor'):p.add_argument('--'+n+'-sha',required=True)
    p.add_argument('--sync',required=True,choices=['N','Y','ABSENT']);build(p.parse_args())
