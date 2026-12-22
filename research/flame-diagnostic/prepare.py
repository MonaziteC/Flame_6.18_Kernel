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
    if(load_module("flamelog")){logline("V29 CDC failed");stop();}
    must(mount("configfs"''').replace('&& !strcmp(name,"boot_watch")','&& (!strcmp(name,"boot_watch")||!strcmp(name,"flamelog"))')
assert s.count('read_boot_id();')==1 and 'load_module("flamelog")' in s
# Keep the controller and its device WLUN awake during this temporary
# diagnostic boot, including gaps between vendor service restarts.
anchor='static int guard(void) {'
assert s.count(anchor)==1
s=s.replace(anchor,r'''static unsigned early_ufs(const char *pattern,const char *value){
    glob_t paths={0};
    unsigned ok=0;
    if(!glob(pattern,0,NULL,&paths) && paths.gl_pathc==1){
        int fd=open(paths.gl_pathv[0],O_WRONLY|O_CLOEXEC|O_NOFOLLOW);
        if(fd>=0){
            ok=write(fd,value,strlen(value))==(ssize_t)strlen(value);
            close(fd);
        }
    }
    globfree(&paths);
    return ok;
}
static void ufs_boot_policy(void){
#define UFS_ROOT "/sys/devices/platform/soc/1d84000.ufshc"
    unsigned mask=early_ufs(UFS_ROOT "/power/control","on\n");
    /* UFS device WLUN 0xd0 maps to SCSI 0xc150 (49488). */
    mask|=early_ufs(UFS_ROOT "/host*/target*/*:0:0:49488/power/control","on\n")<<1;
    mask|=early_ufs(UFS_ROOT "/clkgate_enable","0\n")<<2;
    char msg[32];
    snprintf(msg,sizeof msg,"FL26POWER %u",mask);
    logline(msg);
#undef UFS_ROOT
}
'''+anchor)
anchor='    if(guard()!=prev)stop();'
assert s.count(anchor)==1
s=s.replace(anchor,anchor+'\n    ufs_boot_policy();\n    flame_preflight();')
s='void flame_preflight(void);\n'+s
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
s=change_once(s, needle,r'''        if(!strcmp(p,"start vendor.qseecomd\n")){
            REQUIRE(fputs("    wait /dev/block/bootdevice/by-name/ssd 2\n    mkdir /mnt/vendor/persist/data 0700 system system\n    mkdir /mnt/vendor/persist/secnvm 0770 system system\n",out)>=0);
        }
        if(!strcmp(p,"start surfaceflinger\n")){
            REQUIRE(fputs("    start vendor.qti.hardware.display.allocator\n    start vendor.hwcomposer-2-4\n",out)>=0);
        }
'''+needle)
# Only change an exact root-only group inside the vendor daemon stanza.
s=change_once(s,'    char line[4096],color[4][512];','    int in_qsee=0;\n    char line[4096],color[4][512];')
s=change_once(s,needle,r'''        if(p==line && *p!='#' && *p!='\n')
            in_qsee=!strcmp(p,"service vendor.qseecomd /vendor/bin/qseecomd\n");
        if(in_qsee && p!=line && !strcmp(p,"group root\n")){
            REQUIRE(fputs("    group root wakelock\n",out)>=0);
            continue;
        }
'''+needle)
# Derive node numbers only from the original devtmpfs. Android ueventd
# still assigns the installed SELinux contexts and final file modes.
s=change_once(s,'    node("dev/console",5,1,0600);',r'''    node("dev/console",5,1,0600);
    {
        const char *const seed[]={"/dev/qseecom","/dev/ion"};
        unsigned present=0,created=0;
        for(unsigned i=0;i<2;i++){
            struct stat source;
            if(lstat(seed[i],&source)||!S_ISCHR(source.st_mode)||!major(source.st_rdev))continue;
            present|=1U<<i;
            if(!mknod(seed[i]+1,S_IFCHR|0600,source.st_rdev))created|=1U<<i;
        }
        dprintf(journal,"<5>FL27NODE %u %u\n",present,created);
    }''')
p.write_text(s)

p=Path('probe/fixture.py')
s=p.read_text()
s=change_once(s,r'service vendor.qseecomd /vendor/bin/qseecomd\n',r'service vendor.qseecomd /vendor/bin/qseecomd\n    class core\n    user root\n    group root\nservice vendor.fixture /vendor/bin/fixture\n    group root\n')
s=change_once(s, r'    start vendor.citadeld\n    wait_for_prop vendor.sys.listeners.registered true',
              r'on init\n    start vendor.qseecomd\n    start keymaster-4-0\n    start vendor.citadeld\n    start vendor.keymaster-4-1-citadel\n\non post-fs\n    wait_for_prop vendor.sys.listeners.registered true')
p.write_text(change_once(s, '    exec_start wait_for_strongbox',r'    start surfaceflinger\n    exec_start wait_for_strongbox'))
p=Path('probe/fixture-tool.c')
s=p.read_text()
s=change_once(s,'strstr(buf,"wait_for_prop")','strstr(buf,"wait_for_prop vendor.display.")')
s=change_once(s,r'!strstr(buf,"on property:vendor.sys.listeners.registered=true\n    write /dev/ipa 1")',
              r'''!strstr(buf,"on init\n    wait /dev/block/bootdevice/by-name/ssd 2\n    mkdir /mnt/vendor/persist/data 0700 system system\n    mkdir /mnt/vendor/persist/secnvm 0770 system system\n    start vendor.qseecomd\n    start keymaster-4-0\n    start vendor.citadeld\n    start vendor.keymaster-4-1-citadel\n")||
       !strstr(buf,"on post-fs\n    start vendor.qti.hardware.display.allocator\n    start vendor.hwcomposer-2-4\n    wait_for_prop vendor.sys.listeners.registered true\n    write /dev/ipa 1\n")||
       strstr(buf,"on property:vendor.sys.listeners.registered=true")||
       strstr(buf,"setprop vendor.sys.listeners.registered")''')
p.write_text(change_once(s,'!strstr(buf,"restart_period 60")',r'''!strstr(buf,"restart_period 15\n    class core\n    user root\n    group root wakelock\nservice vendor.fixture /vendor/bin/fixture\n    group root\n")||
       !strstr(buf,"start vendor.qti.hardware.display.allocator\n    start vendor.hwcomposer-2-4\n    start surfaceflinger\n")'''))

# Match the phone's printk.devkmsg=on in the disposable VM. Otherwise
# /dev/kmsg drops the PID1 exec marker after a burst of early messages.
p=Path('probe/smoke.sh')
p.write_text(change_once(p.read_text(),'console=ttyAMA0 rdinit=/init','console=ttyAMA0 printk.devkmsg=on rdinit=/init'))

p=Path('probe/pack.sh')
p.write_text(change_once(p.read_text(),'probe/init.c -o root/init','-I/usr/include/libdrm probe/init.c research/flame-diagnostic/kms_preflight.c -o root/init'))

# Match the real platform bus name. DT paths, phandles and DT checks
# continue to use the upstream /soc@0 node.
p.write_text(change_once(p.read_text(),'androidboot.boot_devices=soc@0/1d84000.ufshc',
                         'androidboot.boot_devices=soc/1d84000.ufshc'))
