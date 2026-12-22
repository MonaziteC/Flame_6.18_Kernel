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
    old=hals(src/'manifest.xml')
    new=hals(tmp/'manifest.xml')
    removed={'android.hardware.graphics.'+i for i in ('allocator','mapper','composer')}
    removed.update(['vendor.display.config','vendor.qti.hardware.display.mapper','vendor.qti.hardware.display.allocator'])
    require(set(old)-set(new)==removed and all(old.get(k)==v for k,v in new.items()),'unexpected HAL changes')
    mk=(tmp/'device-common.mk').read_text()
    for token in ['mapper.minigbm','android.hardware.graphics.allocator-service.minigbm',
                  'com.android.hardware.graphics.composer.drm_hwcomposer','libEGL_mesa','vulkan.freedreno']:
        require(token in mk,token)
    print('Source patch and security actions checked. Product and hardware untested.')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(sys.argv[1]),Path(tmp))
