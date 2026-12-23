"""Run the actual generated floral_rc C function on both vendor rc variants."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import check_profile

ROOT = Path(__file__).resolve().parents[2]
DIAG = 'research/flame-diagnostic'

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
