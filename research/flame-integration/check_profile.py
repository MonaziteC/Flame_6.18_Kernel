"""Exercise the patch in an isolated directory, without modifying the checkout."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def security(rc):
    return [line for line in rc.splitlines() if re.search(
        'strongbox|qsee|keymaster|citadel|listeners.registered|/dev/ipa',line)]

def hals(path):
    return {e.findtext('name'):ET.tostring(e,encoding='unicode').strip()
            for e in ET.parse(path).findall('hal')}

def check_vendor(src, tmp):
    name='flame-vendor.mk'
    before=(src/name).read_text()
    shutil.copyfile(src/name,tmp/name)
    patch=Path(__file__).resolve().with_name('flame-vendor-drm.patch')
    subprocess.run(['git','apply','--check',str(patch)],cwd=tmp,check=True)
    subprocess.run(['git','apply',str(patch)],cwd=tmp,check=True)
    after=(tmp/name).read_text()
    def modules(mk):
        return {line.strip().rstrip(chr(92)).strip() for line in mk.splitlines()
                if line.startswith('    ')}
    removed={'eglSubDriverAndroid','libEGL_adreno','libGLESv1_CM_adreno',
             'libGLESv2_adreno','libq3dtools_adreno','vulkan.adreno',
             'adreno_graphics_driver','gpu_profiling_vulkan_layer'}
    removed.update('vendor_'+lib+'_'+name+'_so' for lib in ('lib','lib64')
                   for name in ('libEGL_adreno','libGLESv2_adreno','libq3dtools_adreno'))
    require(modules(before)-modules(after)==removed,'unexpected vendor package removal')
    require(not modules(after)&removed and not modules(after)-modules(before),'vendor drift')
    require(security(before)==security(after),'security package changes')
    for k in ('libQSEEComAPI','qseecomd','libqtikeymaster4','libadreno_utils'):
        require(k in modules(after),k)
    print('Vendor package delta checked. Transitive ELF dependencies still need product audit.')

def check(src, tmp):
    for name in ['device-common.mk','BoardConfig-common.mk','vendor.prop','manifest.xml','init/init.hardware.rc']:
        (tmp/name).parent.mkdir(exist_ok=True)
        shutil.copyfile(src/name,tmp/name)
    patch=Path(__file__).resolve().with_name('flame-drm.patch')
    subprocess.run(['git','apply','--check',str(patch)],cwd=tmp,check=True)
    subprocess.run(['git','apply',str(patch)],cwd=tmp,check=True)
    rc=(tmp/'init/init.hardware.rc').read_text()
    before=security((src/'init/init.hardware.rc').read_text())
    require(before and before==security(rc),'security actions changed')
    for token in ['vendor.hwcomposer-2-4','vendor.qti.hardware.display.allocator','native_display_primaries_ready']:
        require(token not in rc,token)
    rule=[x.split() for x in (src/'init/ueventd.rc').read_text().splitlines()
          if x.split()[:1]==['/dev/qseecom']]
    require(rule==[['/dev/qseecom','0660','system','drmrpc']],'unexpected qseecom node contract')
    group='    group root wakelock drmrpc'
    require(rc.count(group)==1 and 'service vendor.qseecomd /vendor/bin/qseecomd\n    class core\n    user root\n'+group+'\n' in rc,'daemon group scope')
    old=hals(src/'manifest.xml')
    new=hals(tmp/'manifest.xml')
    removed={'android.hardware.graphics.'+i for i in ('allocator','mapper','composer')}
    removed.update(['vendor.display.config','vendor.qti.hardware.display.mapper','vendor.qti.hardware.display.allocator'])
    require(set(old)-set(new)==removed and all(old.get(k)==v for k,v in new.items()),'unexpected HAL changes')
    props=(tmp/'vendor.prop').read_text().splitlines()
    for k,v in [('ro.hardware.gralloc','minigbm'), ('ro.hardware.vulkan','freedreno'),
                ('ro.hardware.egl','mesa'),('vendor.minigbm.debug','nocompression')]:
        require([line for line in props if line.startswith(k+'=')]==[k+'='+v], k)
    mk=(tmp/'device-common.mk').read_text()
    def settings(body,key):
        return [x for x in body.splitlines() if 'soong_config_set' in x and ','+key+',' in x]
    for key in ('qtidisplay','libion'):
        original=settings((src/'device-common.mk').read_text(),key)
        require(original and original==settings(mk,key),'changed vendor compiler options for '+key)
    for token in ['mapper.minigbm','android.hardware.graphics.allocator-service.minigbm',
                  'com.android.hardware.graphics.composer.drm_hwcomposer','libEGL_mesa','vulkan.freedreno']:
        require(token in mk,token)
    print('Source patch and security actions checked. Product and hardware untested.')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(sys.argv[1]),Path(tmp))
        if len(sys.argv)>2:
            check_vendor(Path(sys.argv[2]),Path(tmp))
