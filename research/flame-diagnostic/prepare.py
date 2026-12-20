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
    if(load_module("flamelog")){logline("V19 CDC failed");stop();}
    must(mount("configfs"''').replace('&& !strcmp(name,"boot_watch")','&& (!strcmp(name,"boot_watch")||!strcmp(name,"flamelog"))')
assert s.count('read_boot_id();')==1 and 'load_module("flamelog")' in s
p.write_text(s)
copyfile(here/'Probe.ps1','probe/Probe.ps1')
p=Path('research/flame-security/kit.sh')
s=p.read_text().replace('cp probe/boot_watch.c ext/', 'cp probe/boot_watch.c ext/\npython3 research/flame-diagnostic/cdc.py').replace('obj-m := boot_watch.o','ccflags-y += -I$(srctree)/drivers/usb/gadget/function\nobj-m := flamelog.o boot_watch.o').replace('-eq 8','-eq 9')
p.write_text(s[:s.index('cp probe/{Probe.ps1')]+'''cp probe/Probe.ps1 kit/
cp research/flame-diagnostic/README.md kit/
''')
