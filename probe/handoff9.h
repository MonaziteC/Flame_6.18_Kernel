// SPDX-License-Identifier: GPL-2.0-only
#include <sys/reboot.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <time.h>
#include <signal.h>
static int journal;
static void notice(const char *s){dprintf(journal,"<5>V9 %s\n",s);}
static _Noreturn void fail9(const char *where){
    int e=errno;
    dprintf(journal,"<3>V9 stop %s errno=%d\n",where,e);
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
// are already mounted. Do not let mount_all format, check or mount physical storage.
static void fstab9(const char *target,const char *src,int primary){
    struct stat st;
    if(lstat(target,&st)&&errno==ENOENT&&!primary)return;
    REQUIRE(!lstat(target,&st)&&S_ISREG(st.st_mode));
    FILE *out=fopen(src,"wx");REQUIRE(out);
    if(primary){
        FILE *in=fopen(target,"r");REQUIRE(in);
        char line[2048],dev[128],mountpoint[128];unsigned mask=0;
        const char *parts[]={"system","system_ext","vendor","product"};
        while(fgets(line,sizeof line,in)){
            if(sscanf(line,"%127s %127s",dev,mountpoint)!=2)continue;
            for(int i=0;i<4;i++)if(!strcmp(dev,parts[i])&&mountpoint[0]=='/'&&!strcmp(mountpoint+1,parts[i])){
                fprintf(out,"%s /%s ext4 ro wait,slotselect,logical,first_stage_mount\n",dev,dev);
                mask|=1u<<i;
            }
        }
        fclose(in);REQUIRE(mask==15);
    }else fputs("# persist is not used for this RAM boot\n",out);
    REQUIRE(!fclose(out));
    REQUIRE(!mount(src,target,NULL,MS_BIND,NULL));
    REQUIRE(!mount(NULL,target,NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
}
static _Noreturn void handoff9(void){
    journal=open("/dev/kmsg",O_WRONLY|O_CLOEXEC);
    REQUIRE(ready==15);
    struct stat st;
    int nested=!lstat("/sys7/system",&st)&&S_ISDIR(st.st_mode);
    REQUIRE(!mount(nested?"/sys7/system":"/sys7","/android/system",NULL,MS_BIND,NULL));
    int root=open("/android",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    REQUIRE(root>=0&&inspect(root,"system/bin/init",1)&&inspect(root,"system/etc/init/hw/init.rc",0));
    int v=open("/android/vendor",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    int fw=stage_gpu(v);close(v);
    if(!fw){
        directory("/android/lib");directory("/android/lib/firmware");
        REQUIRE(!mount("/lib/firmware","/android/lib/firmware",NULL,MS_BIND,NULL));
    }else notice("vendor GPU firmware incomplete");
    notice("system, system_ext, vendor, product mounted");
    // Android bootstrap binaries have a dedicated linker. Only pre-mount runtime
    // when the ELF interpreter needs the runtime APEX before apexd is running.
    int initfd=filein(root,"system/bin/init");REQUIRE(initfd>=0);
    Elf64_Ehdr eh;REQUIRE(read(initfd,&eh,sizeof eh)==sizeof eh);
    REQUIRE(eh.e_phnum<=256&&eh.e_phentsize==sizeof(Elf64_Phdr));
    for(int i=0;i<eh.e_phnum;i++){
        Elf64_Phdr ph;
        REQUIRE(pread(initfd,&ph,sizeof ph,eh.e_phoff+i*sizeof ph)==sizeof ph);
        if(ph.p_type!=PT_INTERP)continue;
        char interp[256]={0};
        REQUIRE(ph.p_filesz>0&&ph.p_filesz<sizeof interp);
        REQUIRE(pread(initfd,interp,ph.p_filesz,ph.p_offset)==(ssize_t)ph.p_filesz);
        int ld=filein(root,interp);
        if(ld<0){apex7(root,"runtime");ld=filein(root,interp);}
        REQUIRE(ld>=0);close(ld);
    }
    close(initfd);close(root);
    fstab9("/android/vendor/etc/fstab.sm8150","/ram.fstab",1);
    fstab9("/android/vendor/etc/fstab.persist","/ram.persist",0);
    REQUIRE(!chdir("/android"));
    const char *dirs[]={"bootstrap-apex","config","storage","odm","system_dlkm","vendor_dlkm","odm_dlkm","first_stage_ramdisk","postinstall","data_mirror","cache","mnt","metadata","debug_ramdisk","second_stage_resources","acct","linkerconfig","sys","proc","dev","data","apex","tmp","mnt_extra",NULL};
    for(int i=0;dirs[i];i++)directory(dirs[i]);
    REQUIRE(!symlink("/system/bin/init","init"));
    REQUIRE(!symlink("/system/etc","etc"));
    REQUIRE(!symlink("/system/bin","bin"));
    REQUIRE(!symlink("/system/bin","sbin"));
    REQUIRE(!symlink("/sys/kernel/debug","d"));
    REQUIRE(!symlink("/storage/self/primary","sdcard"));
    REQUIRE(!symlink("/system/etc/init/hw/init.rc","init.rc"));
    ram("data","mode=0771,uid=1000,gid=1000,size=1536m");
    ram("metadata","mode=0700,size=32m");
    ram("mnt","mode=0755,size=128m");
    directory("mnt/vendor");directory("mnt/product");directory("mnt/vendor/persist");
    ram("debug_ramdisk","mode=0755,size=16m");
    ram("second_stage_resources","mode=0755,size=64m");
    REQUIRE(!mount("tmpfs","dev","tmpfs",MS_NOSUID,"mode=0755,size=128m"));
    directory("dev/pts");directory("dev/socket");directory("dev/dm-user");directory("dev/block");
    REQUIRE(!mount("devpts","dev/pts","devpts",MS_NOSUID|MS_NOEXEC,NULL));
    umask(0);
    node("dev/kmsg",1,11,0600);node("dev/null",1,3,0666);node("dev/zero",1,5,0666);
    node("dev/random",1,8,0666);node("dev/urandom",1,9,0666);node("dev/ptmx",5,2,0666);
    node("dev/console",5,1,0600);
    REQUIRE(!mount("proc","proc","proc",MS_NOSUID|MS_NODEV|MS_NOEXEC,"hidepid=2,gid=3009"));
    REQUIRE(!mount("sysfs","sys","sysfs",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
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
    notice("PID1 exec /system/bin/init selinux_setup");
    execl("/system/bin/init","/system/bin/init","selinux_setup",(char*)NULL);
    fail9("exec PixelOS init");
}
