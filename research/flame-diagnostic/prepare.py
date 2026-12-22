# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
from shutil import copyfile
here=Path(__file__).parent
p=Path('probe/init.c')
s=p.read_text()
s=s[:s.index('    int serial=bound?')]+'''    if(bound){
        must(chdir("/"));
        logline("V18 CDC retained");
        return;
    }
'''+s[s.index('    if(unlink("configs/c.1/acm.usb0")'):]
s=s.replace('acm.usb0','flamelog.usb0').replace('    read_boot_id();','').replace('    must(mount("configfs"', '''    read_boot_id();
    if(load_module("flamelog")){logline("V25 CDC failed");stop();}
    must(mount("configfs"''').replace('&& !strcmp(name,"boot_watch")','&& (!strcmp(name,"boot_watch")||!strcmp(name,"flamelog"))')
assert s.count('read_boot_id();')==1 and 'load_module("flamelog")' in s
p.write_text(s)
copyfile(here/'Probe.ps1','probe/Probe.ps1')
p=Path('research/flame-security/kit.sh')
s=p.read_text().replace('cp probe/boot_watch.c ext/', 'cp probe/boot_watch.c ext/\npython3 research/flame-diagnostic/cdc.py').replace('obj-m := boot_watch.o','ccflags-y += -I$(srctree)/drivers/usb/gadget/function\nobj-m := flamelog.o boot_watch.o').replace('-eq 8','-eq 9')
p.write_text(s[:s.index('cp probe/{Probe.ps1')]+'''cp probe/Probe.ps1 kit/
cp research/flame-diagnostic/README.md kit/
''')

p=Path('probe/handoff9.h')
s=p.read_text()
assert 'restart_period 60' in s
s=s.replace('restart_period 60','restart_period 15')
# Keep the installed vendor post-fs listener barrier and its IPA action in
# place. Stock floral already starts qseecomd and both keymasters earlier.
# Don't transform a changed template silently.
def change_once(s, old, new):
    assert s.count(old) == 1, old
    return s.replace(old, new)
s=change_once(s, r'if(!strcmp(p,"wait_for_prop vendor.sys.listeners.registered true\n")){wait++;continue;}',
                  r'if(!strcmp(p,"wait_for_prop vendor.sys.listeners.registered true\n")){wait++;REQUIRE(fputs("    start vendor.qti.hardware.display.allocator\n    start vendor.hwcomposer-2-4\n",out)>=0);}')
s=change_once(s, r'if(!strcmp(p,"write /dev/ipa 1\n")){ipa++;continue;}',
                  r'if(!strcmp(p,"write /dev/ipa 1\n"))ipa+=wait==1 ? 1 : 2;')
s=change_once(s, r'    REQUIRE(fputs("\non property:vendor.sys.listeners.registered=true\n    write /dev/ipa 1\n",out)>=0);' + '\n', '')
needle='        REQUIRE(fputs(line,out)>=0);'
s=change_once(s, needle,r'''        if(!strcmp(p,"start surfaceflinger\n")){
            REQUIRE(fputs("    start vendor.qti.hardware.display.allocator\n    start vendor.hwcomposer-2-4\n",out)>=0);
        }
'''+needle)
p.write_text(s)

p=Path('probe/fixture.py')
s=p.read_text()
s=change_once(s, r'    start vendor.citadeld\n    wait_for_prop vendor.sys.listeners.registered true',
              r'on init\n    start vendor.qseecomd\n    start keymaster-4-0\n    start vendor.citadeld\n    start vendor.keymaster-4-1-citadel\n\non post-fs\n    wait_for_prop vendor.sys.listeners.registered true')
p.write_text(change_once(s, '    exec_start wait_for_strongbox',r'    start surfaceflinger\n    exec_start wait_for_strongbox'))
p=Path('probe/fixture-tool.c')
s=p.read_text()
s=change_once(s,'strstr(buf,"wait_for_prop")','strstr(buf,"wait_for_prop vendor.display.")')
s=change_once(s,r'!strstr(buf,"on property:vendor.sys.listeners.registered=true\n    write /dev/ipa 1")',
              r'''!strstr(buf,"on init\n    start vendor.qseecomd\n    start keymaster-4-0\n    start vendor.citadeld\n    start vendor.keymaster-4-1-citadel\n")||
       !strstr(buf,"on post-fs\n    start vendor.qti.hardware.display.allocator\n    start vendor.hwcomposer-2-4\n    wait_for_prop vendor.sys.listeners.registered true\n    write /dev/ipa 1\n")||
       strstr(buf,"on property:vendor.sys.listeners.registered=true")||
       strstr(buf,"setprop vendor.sys.listeners.registered")''')
p.write_text(change_once(s,'!strstr(buf,"restart_period 60")',r'''!strstr(buf,"restart_period 15\n")||
       !strstr(buf,"start vendor.qti.hardware.display.allocator\n    start vendor.hwcomposer-2-4\n    start surfaceflinger\n")'''))
