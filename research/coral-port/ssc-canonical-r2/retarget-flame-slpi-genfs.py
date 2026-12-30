#!/usr/bin/env python3
"""Source-only exact F15d-compatible premerge adjustment, no policy loading.
Reads a privately audited vendor CIL from stdin, emits derived CIL to stdout.
Requires independent final strict AV/parity verification against selected vendor.
"""
import re
import sys

BASE='/devices/platform/soc/5c00000.remoteproc/'
RPROC=BASE+'remoteproc/remoteproc0/'
MARKER=BASE+'flame_slpi_manual_boot'
LEAVES={RPROC+'name':'vendor_flame_slpi_gate_name',
        RPROC+'state':'vendor_flame_slpi_gate_state'}
LEGACY_READERS=frozenset('cnd hal_gnss_qti hal_imsrtp hal_rcsservice hal_sensors_default ims location netmgrd obdm_app_202604 port-bridge qtidataservices_app sensors ssr_detector_app vendor_per_mgr vendor_ssr_setup vendor_subsystem_ramdump wcnss_service'.split())
LEGACY_PERMS=frozenset('ioctl read getattr lock map open watch watch_reads'.split())
OLD_ALLOW={d:LEGACY_PERMS for d in LEGACY_READERS}
OLD_ALLOW.update(vendor_init_202604=frozenset('getattr open read write'.split()),vendor_flame_audio_verify=frozenset('getattr read open'.split()))
OLD_DONTAUDIT={'citadel_provision':LEGACY_PERMS,'hal_camera_default':LEGACY_PERMS,'thermal-engine':frozenset(('read',))}
def line(path,kind):
    return f'(genfscon sysfs "{path}" (u object_r {kind} ((s0) (s0))))'
def require(ok,reason):
    if not ok: raise ValueError(reason)
def actual_direct(data,verb):
    ans={}
    for d,p in re.findall(r'^\('+verb+r' (\S+) sysfs_ssr \(file \(([^()]*)\)\)\)$',data,re.M):
        require(d not in ans,'duplicate old direct '+verb+' '+d)
        ans[d]=frozenset(p.split())
    return ans
def retarget(data):
    require(actual_direct(data,'allow')==OLD_ALLOW,'old SSR direct file allow contract changed; review actual vendor first')
    require(actual_direct(data,'dontaudit')==OLD_DONTAUDIT,'old SSR file dontaudit contract changed; review actual vendor first')
    # Detect any existing wrong alias or overlapping new marker before append.
    require('/devices/platform/soc@0/5c00000.remoteproc/remoteproc/remoteproc0/name"' not in data and
            '/devices/platform/soc@0/5c00000.remoteproc/remoteproc/remoteproc0/state"' not in data and
            '/devices/platform/soc@0/5c00000.remoteproc/flame_slpi_manual_boot"' not in data,
            'wrong candidate alias present; select original checked base')
    require('"' + MARKER + '"' not in data,'unexpected existing marker label')
    require(not re.search(r'^\(type vendor_flame_slpi_(?:gate_(?:name|state)|manual_marker)\)',data,re.M),
            'base already has early types; select original checked base')
    result=data
    for path,kind in LEAVES.items():
        old=line(path,'sysfs_ssr')
        require(data.count(old)==1 and data.count('"'+path+'"')==1,
                'missing/duplicate/nonstock exact leaf '+path)
        result=result.replace(old,line(path,kind),1)
    require(result!=data,'no change')
    # Reversing the two exact substitutions recovers every original character.
    rollback=result
    for path,kind in LEAVES.items():
        new=line(path,kind)
        require(rollback.count(new)==1,'bad transformed leaf '+path)
        rollback=rollback.replace(new,line(path,'sysfs_ssr'),1)
    require(rollback==data,'unexpected non-leaf change')
    return result
if __name__=='__main__':
    # Keep exact original newline/byte boundaries, not a normalized text read.
    try:
        raw=sys.stdin.buffer.read().decode('utf-8')
        sys.stdout.buffer.write(retarget(raw).encode('utf-8'))
    except (UnicodeDecodeError,ValueError) as e:
        print('STOP: '+str(e),file=sys.stderr)
        sys.exit(1)
