"""Run the actual generated floral_rc C function on both vendor rc variants."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import check_profile

ROOT = Path(__file__).resolve().parents[2]
DIAG = 'research/flame-diagnostic'

def verify_fstab(device,area,h):
    code=h[h.index('static int stock_firmware'):h.index('// Remove legacy 4.14-kernel BPF version spoof')]
    (area/'fstab.c').write_text('''#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <sys/stat.h>
#include <assert.h>
#include <stdlib.h>
#define REQUIRE assert
#define notice puts
#define mount(...) 0
#define fail9(reason) abort()
''' + code + 'int main(void){fstab9("source","filtered",1);return 0;}')
    subprocess.run(['cc','-Wall','-Wextra','-Werror','fstab.c','-o','fstab'],cwd=area,check=True)
    raw=(device/'init/fstab.hardware').read_text()
    fw_orig=[line.split() for line in raw.splitlines() if '/vendor/firmware_mnt' in line]
    misc_orig=[line.split() for line in raw.splitlines() if ' /misc ' in line]
    check_profile.require(len(fw_orig)==1,'expected one stock firmware rule')
    check_profile.require(len(misc_orig)==1,'expected one stock misc rule')
    for data,expected in [(raw,fw_orig+misc_orig),
                          (raw.replace('ro,shortname','rw,shortname'),misc_orig),
                          (raw.replace('wait,slotselect\n','wait,slotselect,formattable\n'),misc_orig),
                          (raw.replace('emmc','ext4'),fw_orig)]:
        (area/'source').write_text(data)
        subprocess.run(['./fstab'],cwd=area,check=True)
        output=area/'filtered'
        lines=[x.split() for x in output.read_text().splitlines()]
        output.unlink()
        safe=[[p,'/'+p,'ext4','ro','wait,slotselect,logical,first_stage_mount']
              for p in ['system','system_ext','vendor','product']]
        check_profile.require(lines==safe+expected,'unexpected RAM mount list')
    print('Checked firmware slot selection and exclusion of writable partitions')


def verify(device, area):
    for name in ['probe/init.c','probe/handoff9.h','probe/fixture-tool.c','probe/fixture.py',
                 'probe/pack.sh','probe/smoke.sh','research/flame-security/kit.sh',
                 DIAG+'/prepare.py', DIAG+'/Probe.ps1']:
        dst=area/name
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,dst)
    subprocess.run([sys.executable,DIAG+'/prepare.py'],cwd=area,check=True)
    h=(area/'probe/handoff9.h').read_text()
    check_profile.require('FL27NODE' not in h, 'unexpected pre-created nodes')
    verify_fstab(device,area,h)
    code=h[h.index('static void floral_rc'):h.index('// Never pass arbitrary')]
    code=code.replace('/android/vendor/etc/init/hw/init.sm8150.rc','input.rc').replace('/ram.floral.rc','output.rc')
    (area/'rc.c').write_text('''#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <assert.h>
#define REQUIRE assert
#define notice puts
#define mount(...) 0
''' +code+'int main(void){floral_rc();return 0;}')
    subprocess.run(['cc','-Wall','-Wextra','-Werror','rc.c','-o','check'],cwd=area,check=True)
    product=area/'product'
    product.mkdir()
    check_profile.check(device,product)
    for src,legacy in [(device,True),(product,False)]:
        raw=(src/'init/init.hardware.rc').read_text()
        (area/'input.rc').write_text(raw)
        result=subprocess.check_output(['./check'],cwd=area,text=True)
        check_profile.require('floral readiness actions installed' in result, result)
        rc=(area/'output.rc').read_text()
        (area/'output.rc').unlink()
        for svc in ['vendor.hwcomposer-2-4','vendor.qti.hardware.display.allocator']:
            check_profile.require(rc.count('start '+svc+'\n')==int(legacy),'wrong graphics service count')
        check_profile.require(rc.count('group root wakelock drmrpc\n')==1,'daemon group error')
        for command in ['wait_for_prop vendor.sys.listeners.registered true','exec_start wait_for_strongbox',
                        'start keymaster-4-0','start vendor.keymaster-4-1-citadel','start surfaceflinger']:
            check_profile.require(rc.count('    '+command+'\n')==1,command)
        check_profile.require('setprop vendor.sys.listeners.registered' not in rc,'listener override')
    print('RAM handoff preserved stock and DRM service selection')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t:
        verify(Path(sys.argv[1]).resolve(),Path(t))
