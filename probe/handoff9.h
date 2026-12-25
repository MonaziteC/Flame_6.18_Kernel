// SPDX-License-Identifier: GPL-2.0-only
#include <sys/reboot.h>
#include <dirent.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <time.h>
#include <signal.h>
static int journal;
static void notice(const char *s){dprintf(journal,"<5>V18 %s\n",s);}
static _Noreturn void fail9(const char *where){
    int e=errno;
    dprintf(journal,"<3>V18 stop %s errno=%d\n",where,e);
    sleep(8);reboot(RB_AUTOBOOT);_exit(1);
}
#define REQUIRE(x) do{if(!(x))fail9(#x);}while(0)
static void directory(const char *s){
    struct stat st;
    if(mkdir(s,0755)<0&&errno!=EEXIST)fail9(s);
    if(lstat(s,&st)||!S_ISDIR(st.st_mode))fail9(s);
}
static void ram(const char *s,const char *opts){
    directory(s);if(mount("tmpfs",s,"tmpfs",MS_NOSUID|MS_NODEV,opts))fail9(s);
}
static void node(const char *p,int a,int b,int mode){
    if(mknod(p,S_IFCHR|mode,makedev(a,b)))fail9(p);
}
// Keep BLKROSET locked across exec. The filter cannot be removed by init or its children.
static void block_guard(void){
    struct sock_filter rules[]={
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,nr)),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,SYS_ioctl,1,0),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,54,0,3), // ARM compat ioctl
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,args[1])),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,BLKROSET,0,1),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ERRNO|EPERM),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW)
    };
    struct sock_fprog prog={.len=sizeof rules/sizeof rules[0],.filter=rules};
    REQUIRE(syscall(SYS_seccomp,SECCOMP_SET_MODE_FILTER,0,&prog)==0);
}
// Replace the two device-specific mount lists in RAM only. The logical partitions
// are already mounted. Retain exact stock firmware, misc, metadata, userdata and zram rules.
// RAM-only adaptation for the floral rc. Never claim secure services are ready.
static void floral_rc(void){
    const char *target="/android/vendor/etc/init/hw/init.sm8150.rc";
    const char *src="/ram.floral.rc";
    struct stat st;
    if(lstat(target,&st)||!S_ISREG(st.st_mode)){notice("floral rc absent");return;}
    FILE *in=fopen(target,"r"),*out=fopen(src,"wx");
    REQUIRE(in&&out);
    unsigned wait=0,ipa=0,svc=0,display=0,colors=0;
    char line[4096],color[4][512];
    while(fgets(line,sizeof line,in)){
        char *p=line+strspn(line," \t");
        if(!strcmp(p,"wait_for_prop vendor.sys.listeners.registered true\n")){wait++;continue;}
        if(!strcmp(p,"write /dev/ipa 1\n")){ipa++;continue;}
        if(!strcmp(p,"wait_for_prop vendor.display.native_display_primaries_ready 1\n")){display++;continue;}
        if(display && colors<4 && !strncmp(p,"setprop ro.surface_flinger.display_primary_",strlen("setprop ro.surface_flinger.display_primary_")) && strlen(line)<sizeof color[0]){
            strcpy(color[colors++],line);continue;
        }
        REQUIRE(fputs(line,out)>=0);
        if(!strcmp(p,"service vendor.qseecomd /vendor/bin/qseecomd\n")){
            svc++;REQUIRE(fputs("    restart_period 60\n",out)>=0);
        }
    }
    REQUIRE(!ferror(in));fclose(in);
    REQUIRE(fputs("\non property:vendor.sys.listeners.registered=true\n    write /dev/ipa 1\n",out)>=0);
    if(display){
        REQUIRE(fputs("\non property:vendor.display.native_display_primaries_ready=1\n",out)>=0);
        for(unsigned i=0;i<colors;i++)REQUIRE(fputs(color[i],out)>=0);
    }
    REQUIRE(!fclose(out));
    if(wait!=1||ipa!=1||svc!=1||display>1||(display&&colors!=4)){
        notice("unrecognized floral rc; unchanged");return;
    }
    REQUIRE(!mount(src,target,NULL,MS_BIND,NULL));
    REQUIRE(!mount(NULL,target,NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
    notice("floral readiness actions installed");
}
// Never pass arbitrary vendor fstab text or user-data entries to mount_all.
static int stock_firmware(const char *s){
    char d[128],m[128],t[16],o[256],f[64],extra;
    return sscanf(s,"%127s %127s %15s %255s %63s %c",d,m,t,o,f,&extra)==5 &&
        !strcmp(d,"/dev/block/bootdevice/by-name/modem") && !strcmp(m,"/vendor/firmware_mnt") &&
        !strcmp(t,"vfat") && !strcmp(o,"ro,shortname=lower,uid=0,gid=1000,dmask=227,fmask=337,context=u:object_r:firmware_file:s0") && !strcmp(f,"wait,slotselect");
}
static int stock_misc(const char *s){
    char d[128],m[128],t[16],o[32],f[32],extra;
    return sscanf(s,"%127s %127s %15s %31s %31s %c",d,m,t,o,f,&extra)==5 &&
        !strcmp(d,"/dev/block/bootdevice/by-name/misc") && !strcmp(m,"/misc") &&
        !strcmp(t,"emmc") && !strcmp(o,"defaults") && !strcmp(f,"defaults");
}
static int stock_metadata(const char *s){
    char d[128],m[128],t[16],o[256],f[256],extra;
    return sscanf(s,"%127s %127s %15s %255s %255s %c",d,m,t,o,f,&extra)==5 &&
        !strcmp(d,"/dev/block/by-name/metadata") && !strcmp(m,"/metadata") &&
        !strcmp(t,"ext4") &&
        !strcmp(o,"noatime,nosuid,nodev,discard,data=journal,commit=1") &&
        !strcmp(f,"wait,formattable,first_stage_mount,check");
}
static int stock_userdata(const char *s){
    char d[128],m[128],t[16],o[256],f[512],extra;
    return sscanf(s,"%127s %127s %15s %255s %511s %c",d,m,t,o,f,&extra)==5 &&
        !strcmp(d,"/dev/block/bootdevice/by-name/userdata") && !strcmp(m,"/data") &&
        !strcmp(t,"f2fs") &&
        !strcmp(o,"noatime,nosuid,nodev,discard,reserve_root=32768,resgid=1065,fsync_mode=nobarrier") &&
        !strcmp(f,"latemount,wait,check,quota,formattable,fileencryption=ice,reservedsize=128M,sysfs_path=/dev/sys/block/bootdevice,keydirectory=/metadata/vold/metadata_encryption,checkpoint=fs");
}
static int stock_zram(const char *s){
    char d[128],m[128],t[16],o[32],f[256],extra;
    return sscanf(s,"%127s %127s %15s %31s %255s %c",d,m,t,o,f,&extra)==5 &&
        !strcmp(d,"/dev/block/zram0") && !strcmp(m,"none") &&
        !strcmp(t,"swap") && !strcmp(o,"defaults") &&
        !strcmp(f,"zramsize=2147483648,max_comp_streams=8,zram_backingdev_size=512M");
}
#include <sys/xattr.h>
static void fstab9(const char *target,const char *src,int primary){
    struct stat st;
    if(lstat(target,&st)&&errno==ENOENT&&!primary)return;
    REQUIRE(!lstat(target,&st)&&S_ISREG(st.st_mode));
    FILE *out=fopen(src,"wx");REQUIRE(out);
    if(primary){
        FILE *in=fopen(target,"r");REQUIRE(in);
        char line[2048],dev[128],mountpoint[128];unsigned mask=0,firmware=0,misc=0,meta=0,udata=0,zram=0;
        const char *parts[]={"system","system_ext","vendor","product"};
        while(fgets(line,sizeof line,in)){
            if(!strchr(line,'\n')&&!feof(in))fail9("oversize fstab line");
            if(stock_firmware(line)){
                REQUIRE(!firmware);
                firmware=1;
                REQUIRE(fputs("/dev/block/bootdevice/by-name/modem /vendor/firmware_mnt vfat ro,shortname=lower,uid=0,gid=1000,dmask=227,fmask=337,context=u:object_r:firmware_file:s0 wait,slotselect\n",out)>=0);
                continue;
            }
            if(stock_misc(line)){
                REQUIRE(!misc);
                misc=1;
                REQUIRE(fputs("/dev/block/bootdevice/by-name/misc /misc emmc defaults defaults\n",out)>=0);
                continue;
            }
            if(stock_metadata(line)){
                REQUIRE(!meta);meta=1;
                REQUIRE(fputs("/dev/block/bootdevice/by-name/metadata /metadata ext4 noatime,nosuid,nodev,discard,data=journal,commit=1 wait,formattable,check\n",out)>=0);
                continue;
            }
            if(stock_userdata(line)){
                REQUIRE(!udata);udata=1;
                /* Fresh erased test userdata only: standard fscrypt v2. */
                REQUIRE(fputs("/dev/block/bootdevice/by-name/userdata /data f2fs noatime,nosuid,nodev,discard,reserve_root=32768,resgid=1065,fsync_mode=nobarrier latemount,wait,check,quota,formattable,fileencryption=aes-256-xts:aes-256-cts:v2,reservedsize=128M,sysfs_path=/dev/sys/block/bootdevice,checkpoint=fs\n",out)>=0);
                continue;
            }
            if(stock_zram(line)){
                REQUIRE(!zram);zram=1;
                REQUIRE(fputs("/dev/block/zram0 none swap defaults zramsize=2147483648,max_comp_streams=8,zram_backingdev_size=512M\n",out)>=0);
                continue;
            }
            if(sscanf(line,"%127s %127s",dev,mountpoint)!=2)continue;
            for(int i=0;i<4;i++)if(!strcmp(dev,parts[i])&&mountpoint[0]=='/'&&!strcmp(mountpoint+1,parts[i])){
                fprintf(out,"%s /%s ext4 ro wait,slotselect,logical,first_stage_mount\n",dev,dev);
                mask|=1u<<i;
            }
        }
        REQUIRE(!ferror(in));fclose(in);REQUIRE(mask==15 && meta && udata && zram);
        notice(firmware?"stock firmware mount rule retained":"no exact stock firmware rule; skipped");
        notice(misc?"stock misc partition rule retained":"no exact stock misc rule; skipped");
        notice("real-userdata: exact metadata, userdata and zram rules adapted");
    }else fputs("# persist is not used for this RAM boot\n",out);
    REQUIRE(!fclose(out));
    REQUIRE(!chmod(src,st.st_mode&0777));
    {
        char ctx[256];
        ssize_t n=lgetxattr(target,"security.selinux",ctx,sizeof ctx);
        if(n>0&&lsetxattr(src,"security.selinux",ctx,(size_t)n,0)<0)
            notice("fstab selinux xattr copy skipped");
    }
    REQUIRE(!mount(src,target,NULL,MS_BIND,NULL));
    REQUIRE(!mount(NULL,target,NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
}
// Remove legacy 4.14-kernel BPF version spoof in RAM only so NetBpfLoad and
// netd1shot observe the real Linux 6.18 kernel version via uname().
static void product_prop9(void){
    const char *target="/android/product/etc/build.prop";
    const char *dst="/ramcfg/ram.product.prop";
    struct stat st;
    if(lstat(target,&st)||!S_ISREG(st.st_mode))return;
    FILE *in=fopen(target,"r"),*dstf=fopen(dst,"wx");
    REQUIRE(in&&dstf);
    char line[4096];
    unsigned stripped=0;
    int at_bol=1;
    while(fgets(line,sizeof line,in)){
        int has_nl=strchr(line,'\n')!=NULL;
        if(at_bol){
            char *q=line+strspn(line," \t");
            if(!strncmp(q,"ro.bpf.kver_override=",21)){
                stripped++;
                at_bol=has_nl;
                continue;
            }
        }
        REQUIRE(fputs(line,dstf)>=0);
        at_bol=has_nl;
    }
    REQUIRE(!ferror(in));fclose(in);
    REQUIRE(!fclose(dstf));
    if(!stripped){unlink(dst);return;}
    REQUIRE(!chmod(dst,st.st_mode&0777));
    {
        char ctx[256];
        ssize_t n=lgetxattr(target,"security.selinux",ctx,sizeof ctx);
        if(n>0&&lsetxattr(dst,"security.selinux",ctx,(size_t)n,0)<0)
            notice("product prop selinux xattr copy skipped");
    }
    REQUIRE(!mount(dst,target,NULL,MS_BIND,NULL));
    REQUIRE(!mount(NULL,target,NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
    notice("stripped ro.bpf.kver_override from product build.prop");
}
// Bind-mount a small RAM-only ext4 file with matching mode and SELinux xattr
// over a read-only vendor file (e.g. broken VINTF fragments or init .rc files).
static int ramcfg_text9(const char *target,const char *dst,const char *body){
    struct stat st;
    if(lstat(target,&st)||!S_ISREG(st.st_mode))return 0;
    FILE *out=fopen(dst,"wx");REQUIRE(out);
    REQUIRE(fputs(body,out)>=0);
    REQUIRE(!fclose(out));
    REQUIRE(!chmod(dst,st.st_mode&0777));
    char ctx[256];
    ssize_t n=lgetxattr(target,"security.selinux",ctx,sizeof ctx);
    if(n>0&&lsetxattr(dst,"security.selinux",ctx,(size_t)n,0)<0)
        notice("ramcfg selinux xattr copy skipped");
    REQUIRE(!mount(dst,target,NULL,MS_BIND,NULL));
    REQUIRE(!mount(NULL,target,NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
    return 1;
}
// Neutralize crashing legacy 4.14 thermal and USB AIDL HAL declarations in RAM
// only so system_server does not deadlock in ServiceManager.waitForDeclaredService().
static void pstore_tail9(const char *dir,const char *name){
    char path[128],buf[8193];
    snprintf(path,sizeof path,"%s/%s",dir,name);
    int fd=open(path,O_RDONLY);
    if(fd<0)return;
    struct stat st;
    if(fstat(fd,&st)<0){close(fd);return;}
    dprintf(journal,"<5>V18 pstore file=%s size=%lld\n",name,(long long)st.st_size);
    if(strncmp(name,"dmesg-",6)&&strncmp(name,"console-",8)){close(fd);return;}
    off_t off=st.st_size>8192?st.st_size-8192:0;
    if(off>0)lseek(fd,off,SEEK_SET);
    ssize_t n=read(fd,buf,8192);
    close(fd);
    if(n<=0)return;
    buf[n]=0;
    char *p=buf;
    if(off>0){char *nl=strchr(p,'\n');if(nl)p=nl+1;}
    int lines=0;
    while(*p&&lines<90){
        char *nl=strchr(p,'\n');
        size_t len=nl?(size_t)(nl-p):strlen(p);
        while(len>0&&(p[len-1]=='\r'||p[len-1]==' '))len--;
        if(len>0){
            if(len>180)len=180;
            dprintf(journal,"<5>V18 PS[%s] %.*s\n",name,(int)len,p);
            lines++;
            if((lines&7)==0)usleep(5000);
        }
        if(!nl)break;
        p=nl+1;
    }
}
static void pstore_dump9(void){
    mkdir("/pstore",0700);
    if(mount("pstore","/pstore","pstore",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL)<0){
        dprintf(journal,"<5>V18 pstore mount err=%d\n",errno);
        rmdir("/pstore");
        return;
    }
    DIR *d=opendir("/pstore");
    int count=0;
    if(d){
        struct dirent *de;
        while((de=readdir(d))!=NULL){
            if(de->d_name[0]=='.')continue;
            pstore_tail9("/pstore",de->d_name);
            count++;
            if(count>=6)break;
        }
        closedir(d);
    }
    if(!count)dprintf(journal,"<5>V18 pstore empty\n");
    umount("/pstore");
    rmdir("/pstore");
}
static void vintf_unblock9(void){
    pstore_dump9();
    static const char empty_vintf[]="<manifest version=\"9.0\" type=\"device\">\n</manifest>\n";
    static const char empty_rc[]="# disabled in 6.18 RAM boot\n";
    int n=0;
    n+=ramcfg_text9("/android/vendor/etc/vintf/manifest/android.hardware.thermal-service.pixel.xml",
                    "/ramcfg/ram.vintf.thermal",empty_vintf);
    n+=ramcfg_text9("/android/vendor/etc/vintf/manifest/android.hardware.usb-service.xml",
                    "/ramcfg/ram.vintf.usb",empty_vintf);
    n+=ramcfg_text9("/android/vendor/etc/init/android.hardware.thermal-service.pixel.rc",
                    "/ramcfg/ram.rc.thermal",empty_rc);
    n+=ramcfg_text9("/android/vendor/etc/init/android.hardware.usb-service.rc",
                    "/ramcfg/ram.rc.usb",empty_rc);
    n+=ramcfg_text9("/android/vendor/etc/vintf/manifest/android.hardware.vibrator-service.cs40l25.xml",
                    "/ramcfg/ram.vintf.vibrator",empty_vintf);
    n+=ramcfg_text9("/android/vendor/etc/init/android.hardware.vibrator-service.cs40l25.rc",
                    "/ramcfg/ram.rc.vibrator",empty_rc);
    if(n)dprintf(journal,"<5>V18 masked %d crashing thermal/usb/vibrator overlays\n",n);
}
// Check the actual ELF interpreter before replacing PID 1. Never execute
// Android init as a normal child or skip its SELinux policy setup.
static int linkcheck(const char *path,const char *libs){
    int p[2]; REQUIRE(!pipe2(p,O_CLOEXEC));
    pid_t child=fork();REQUIRE(child>=0);
    if(!child){
        alarm(6);
        close(p[0]);
        if(dup2(p[1],2)<0)_exit(125);
        int nullfd=open("/dev/null",O_RDWR);
        if(nullfd<0||dup2(nullfd,1)<0)_exit(125);
        if(libs&&setenv("LD_LIBRARY_PATH",libs,1))_exit(125);
        execl(path,path,"--list","/system/bin/init",(char*)NULL);
        _exit(127);
    }
    close(p[1]);
    char buf[481];ssize_t n;int lines=0;
    while((n=read(p[0],buf,sizeof buf-1))>0){
        buf[n]=0;
        for(int i=0;i<n;i++)if(buf[i]=='\n'||buf[i]=='\r')buf[i]=' ';
        if(lines++<6)dprintf(journal,"<3>V18 ld: %s\n",buf);
    }
    close(p[0]);int status;
    REQUIRE(waitpid(child,&status,0)==child);
    int rc=WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);
    dprintf(journal,"<4>V18 linker=%s search=%s exit=%d\n",path,libs?"explicit":"default",rc);
    return rc==0;
}
static void stage10(const char *interp){
    int copy=fcntl(journal,F_DUPFD_CLOEXEC,6);REQUIRE(copy>=0);journal=copy;
    int fd=open("/dev/null",O_RDWR);REQUIRE(fd>=0);
    REQUIRE(dup2(fd,0)==0&&dup2(journal,1)==1&&dup2(journal,2)==2);
    if(fd>2)close(fd);
    if(!*interp)return;
    if(linkcheck(interp,NULL))return;
    const char *libs="/system/lib64/bootstrap:/apex/com.android.runtime/lib64/bionic:/system/lib64:/apex/com.android.runtime/lib64:/system_ext/lib64";
    if(linkcheck(interp,libs)){
        REQUIRE(!setenv("LD_LIBRARY_PATH",libs,1));
        notice("linker fallback selected");
    }else notice("linker --list failed, retaining original interpreter search");
}
// Prefer PixelOS's labeled ext4 root. Keep the synthetic layout only for
// images that have no Android root directories. All tests precede moving mounts.
static int native_root(void){
    const char *dirs[]={"system","system_ext","vendor","product","dev","proc","sys",
        "data","metadata","mnt","apex","linkerconfig","debug_ramdisk",
        "second_stage_resources",NULL};
    struct stat st;
    for(int i=0;dirs[i];++i){
        char path[160];snprintf(path,sizeof path,"/sys7/%s",dirs[i]);
        if(lstat(path,&st)||!S_ISDIR(st.st_mode)){
            dprintf(journal,"<5>V18 no native mountpoint %s\n",dirs[i]);return 0;
        }
    }
    if(lstat("/sys7/init",&st)||!S_ISLNK(st.st_mode))return 0;
    for(int i=1;i<4;i++){
        char path[160];snprintf(path,sizeof path,"/sys7/%s",dirs[i]);
        REQUIRE(!mount(targets[i],path,NULL,MS_MOVE,NULL));
    }
    REQUIRE(!mount("/sys7","/android",NULL,MS_MOVE,NULL));
    notice("using PixelOS system-as-root");
    return 1;
}
// Old vendor profiles may abort CgroupSetup before the Android system/apps
// split. Seed the actual v2 hierarchy without capturing the legacy v1 CPU,
// cpuset and blkio controllers. A later cgroup2 mount sees the same tree.
#include <sys/statfs.h>
#include <linux/magic.h>
static void prepare_groups(void){
    const char *base="sys/fs/cgroup";
    struct statfs fs;
    unsigned long flags=MS_NODEV|MS_NOEXEC|MS_NOSUID;
    if(mount("none",base,"cgroup2",flags,"memory_recursiveprot")<0)
        REQUIRE(!mount("none",base,"cgroup2",flags,NULL));
    REQUIRE(!statfs(base,&fs)&&fs.f_type==CGROUP2_SUPER_MAGIC);
    const char *paths[]={base,"sys/fs/cgroup/apps","sys/fs/cgroup/system"};
    const char *files[]={"cgroup.procs","cgroup.threads","cgroup.subtree_control"};
    for(int i=0;i<3;i++){
        const char *path=paths[i];
        if(i)directory(path);
        REQUIRE(!chown(path,1000,1000)&&!chmod(path,0775));
        int d=open(path,O_DIRECTORY|O_RDONLY|O_CLOEXEC);
        REQUIRE(d>=0);
        for(int j=0;j<3;j++){
            REQUIRE(!fchownat(d,files[j],1000,1000,0));
            REQUIRE(!fchmodat(d,files[j],0664,0));
        }
        int ctl=openat(d,"cgroup.subtree_control",O_WRONLY|O_CLOEXEC);
        if(ctl<0||write(ctl,"+memory",7)!=7)
            dprintf(journal,"<4>V18 memory controller unavailable on %s errno=%d\n",path,errno);
        if(ctl>=0)close(ctl);
        close(d);
    }
    // Drop our mount before init mounts the same hierarchy at the same point.
    // The default cgroup2 hierarchy lives independently of any single mount.
    REQUIRE(!umount(base));
    notice("cgroup2 system and apps ready");
}
// Mount a tiny RAM-only ext4 image for bind-mounted fstab overlays.
// Android SELinux uses fs_use_xattr on ext4 (unlike tmpfs, which uses
// fs_use_trans and drops pre-policy security.selinux xattrs on policy load).
static void mount_ramcfg(void){
    directory("/ramcfg");
    int fd=open("/ramcfg.ext4",O_RDWR|O_CLOEXEC);
    REQUIRE(fd>=0);
    int ctl=open("/dev/loop-control",O_RDWR|O_CLOEXEC);
    REQUIRE(ctl>=0);
    int id=ioctl(ctl,LOOP_CTL_GET_FREE);
    close(ctl);
    REQUIRE(id>=0);
    char node[64];
    snprintf(node,sizeof node,"/dev/loop%d",id);
    int l=open(node,O_RDWR|O_CLOEXEC);
    REQUIRE(l>=0);
    struct loop_config cfg={.fd=(uint32_t)fd,.info={.lo_flags=LO_FLAGS_AUTOCLEAR}};
    REQUIRE(!ioctl(l,LOOP_CONFIGURE,&cfg));
    close(fd);
    REQUIRE(!mount(node,"/ramcfg","ext4",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
    close(l);
}
static _Noreturn void handoff9(void){
    journal=open("/dev/kmsg",O_WRONLY|O_CLOEXEC);
    REQUIRE(ready==15);
    struct stat st;
    int nested=!lstat("/sys7/system",&st)&&S_ISDIR(st.st_mode);
    int sar=nested&&native_root();
    if(!sar)REQUIRE(!mount(nested?"/sys7/system":"/sys7","/android/system",NULL,MS_BIND,NULL));
    int root=open("/android",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    REQUIRE(root>=0&&inspect(root,"system/bin/init",1)&&inspect(root,"system/etc/init/hw/init.rc",0));
    int v=open("/android/vendor",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    int fw=stage_gpu(v);close(v);
    if(!fw&&!sar){
        directory("/android/lib");directory("/android/lib/firmware");
        REQUIRE(!mount("/lib/firmware","/android/lib/firmware",NULL,MS_BIND,NULL));
    }else if(fw)notice("vendor GPU firmware incomplete");
    notice("system, system_ext, vendor, product mounted");
    // Android bootstrap binaries have a dedicated linker. Only pre-mount runtime
    // when the ELF interpreter needs the runtime APEX before apexd is running.
    int initfd=filein(root,"system/bin/init");REQUIRE(initfd>=0);
    Elf64_Ehdr eh;REQUIRE(read(initfd,&eh,sizeof eh)==sizeof eh);
    REQUIRE(eh.e_phnum<=256&&eh.e_phentsize==sizeof(Elf64_Phdr));
    char interp[256]={0};
    for(int i=0;i<eh.e_phnum;i++){
        Elf64_Phdr ph;
        REQUIRE(pread(initfd,&ph,sizeof ph,eh.e_phoff+i*sizeof ph)==sizeof ph);
        if(ph.p_type!=PT_INTERP)continue;
        REQUIRE(!interp[0]);
        REQUIRE(ph.p_filesz>0&&ph.p_filesz<sizeof interp);
        REQUIRE(pread(initfd,interp,ph.p_filesz,ph.p_offset)==(ssize_t)ph.p_filesz);
        int ld=filein(root,interp);
        if(ld<0){if(sar)ram("/android/apex","mode=0755,size=8m");apex7(root,"runtime");ld=filein(root,interp);}
        REQUIRE(ld>=0);close(ld);
    }
    close(initfd);close(root);
    floral_rc();
    mount_ramcfg();
    fstab9("/android/vendor/etc/fstab.sm8150","/ramcfg/ram.fstab",1);
    fstab9("/android/vendor/etc/fstab.persist","/ramcfg/ram.persist",0);
    product_prop9();
    vintf_unblock9();
    REQUIRE(!mount(NULL,"/ramcfg",NULL,MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
    REQUIRE(!chdir("/android"));
    if(!sar){
    const char *dirs[]={"bootstrap-apex","config","storage","odm","system_dlkm","vendor_dlkm","odm_dlkm","first_stage_ramdisk","postinstall","data_mirror","cache","mnt","metadata","debug_ramdisk","second_stage_resources","acct","linkerconfig","sys","proc","dev","data","apex","tmp","mnt_extra",NULL};
    for(int i=0;dirs[i];i++)directory(dirs[i]);
    REQUIRE(!symlink("/system/bin/init","init"));
    REQUIRE(!symlink("/system/etc","etc"));
    REQUIRE(!symlink("/system/bin","bin"));
    REQUIRE(!symlink("/system/bin","sbin"));
    REQUIRE(!symlink("/sys/kernel/debug","d"));
    REQUIRE(!symlink("/storage/self/primary","sdcard"));
    REQUIRE(!symlink("/system/etc/init/hw/init.rc","init.rc"));
    }
    /* Keep mountpoints on the underlying root; Android mounts real partitions. */
    directory("data");directory("metadata");
    ram("mnt","mode=0755,size=128m");
    directory("mnt/vendor");directory("mnt/product");directory("mnt/vendor/persist");
    if(!fw){
        directory("mnt/firmware");
        REQUIRE(!mount("/lib/firmware","mnt/firmware",NULL,MS_BIND,NULL));
    }
    ram("debug_ramdisk","mode=0755,size=16m");
    ram("second_stage_resources","mode=0755,size=64m");
    REQUIRE(!mount("tmpfs","dev","tmpfs",MS_NOSUID,"mode=0755,size=128m"));
    directory("dev/pts");directory("dev/socket");directory("dev/dm-user");directory("dev/block");
    REQUIRE(!mount("devpts","dev/pts","devpts",MS_NOSUID|MS_NOEXEC,NULL));
    umask(0);
    node("dev/kmsg",1,11,0600);node("dev/null",1,3,0666);node("dev/zero",1,5,0666);
    node("dev/random",1,8,0666);node("dev/urandom",1,9,0666);node("dev/ptmx",5,2,0666);
    node("dev/console",5,1,0600);
    struct stat ctl;
    if(!stat("/dev/mapper/control",&ctl)&&S_ISCHR(ctl.st_mode))
        REQUIRE(!mknod("dev/device-mapper",S_IFCHR|0600,ctl.st_rdev));
    REQUIRE(!mount("proc","proc","proc",MS_NOSUID|MS_NODEV|MS_NOEXEC,"hidepid=2,gid=3009"));
    gid_t groups[]={3009};
    REQUIRE(!setgroups(1,groups));
    REQUIRE(!chmod("proc/cmdline",0440));
    if(chmod("proc/bootconfig",0440)&&errno!=ENOENT)fail9("bootconfig mode");
    REQUIRE(!mount("sysfs","sys","sysfs",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
    prepare_groups();
    REQUIRE(!mount("selinuxfs","sys/fs/selinux","selinuxfs",0,NULL));
    REQUIRE(!mount(".","/",NULL,MS_MOVE,NULL));
    REQUIRE(!chroot(".")&&!chdir("/"));
    REQUIRE(getpid()==1);
    REQUIRE(!clearenv());
    REQUIRE(!setenv("PATH","/system/bin:/system/xbin:/vendor/bin",1));
    REQUIRE(!setenv("INIT_STARTED_AT","1",1));
    REQUIRE(!setenv("ANDROID_ROOT","/system",1));
    REQUIRE(!setenv("ANDROID_DATA","/data",1));
    signal(SIGPIPE,SIG_DFL);
    block_guard();
    stage10(interp);
    usleep(350000);
    notice("PID1 exec /system/bin/init selinux_setup");
    execl("/system/bin/init","/system/bin/init","selinux_setup",(char*)NULL);
    fail9("exec PixelOS init");
}
