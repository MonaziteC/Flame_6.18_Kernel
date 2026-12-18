// CI only. This executable is never included in the phone images.
#define _GNU_SOURCE
#include <stdio.h>
#include <sys/sysmacros.h>
#include <termios.h>
#include <stdlib.h>
static int loopback(int log);

#include <string.h>
#include <unistd.h>
#include <sys/statfs.h>
#include <sys/reboot.h>
#include <sys/statvfs.h>
#include <sys/ioctl.h>
#include <linux/fs.h>
#include <linux/magic.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/wait.h>
#include <sys/mount.h>
#include <sys/stat.h>
static int check_group(const char *parent,int uid){
    char u[128],p[160],path[192],buf[128]={0};
    snprintf(u,sizeof u,"/sys/fs/cgroup/%s/uid_%d",parent,uid);
    if(mkdir(u,0775))return 1;
    pid_t child=fork();
    if(child<0)return 2;
    if(!child){alarm(5);pause();_exit(1);}
    snprintf(p,sizeof p,"%s/pid_%d",u,child);
    if(mkdir(p,0775))return 3;
    snprintf(path,sizeof path,"%s/cgroup.procs",p);
    int fd=open(path,O_WRONLY);
    if(fd<0||dprintf(fd,"%d",child)<0)return 4;
    close(fd);fd=open(path,O_RDONLY);
    if(fd<0||read(fd,buf,sizeof buf-1)<1)return 5;
    close(fd);int got=0;
    if(sscanf(buf,"%d",&got)!=1||got!=child)return 6;
    kill(child,SIGKILL);waitpid(child,NULL,0);
    return 0;
}
int main(int argc,char **argv){
    int log=open("/dev/kmsg",O_WRONLY);
    if(getpid()!=1||argc!=2||strcmp(argv[1],"selinux_setup"))return 1;
    char buf[2048]={0};int f=open("/vendor/etc/fstab.sm8150",O_RDONLY);
    if(read(f,buf,sizeof buf-1)<=0||strstr(buf,"formattable")||!strstr(buf,"system_ext"))return 2;
    close(f);memset(buf,0,sizeof buf);
    f=open("/vendor/etc/init/hw/init.sm8150.rc",O_RDONLY);
    if(read(f,buf,sizeof buf-1)<=0||strstr(buf,"wait_for_prop")||
       !strstr(buf,"on property:vendor.sys.listeners.registered=true\n    write /dev/ipa 1")||
       !strstr(buf,"restart_period 60")||!strstr(buf,"exec_start wait_for_strongbox")||
       !strstr(buf,"start vendor.citadeld")||!strstr(buf,"on property:vendor.display.native_display_primaries_ready=1"))return 14;
    close(f);
    struct statfs st;
    if(statfs("/data",&st)||st.f_type!=TMPFS_MAGIC||statfs("/metadata",&st)||st.f_type!=TMPFS_MAGIC)return 3;
    struct statvfs v;
    if(statvfs("/system",&v)||!(v.f_flag&ST_RDONLY)||statvfs("/vendor",&v)||!(v.f_flag&ST_RDONLY))return 4;
    if(ioctl(-1,BLKROSET,NULL)!=-1||errno!=EPERM)return 5;
    if(access("/mnt/firmware/qcom/a640_gmu.bin",R_OK))return 6;
    if(statvfs("/",&v)||!(v.f_flag&ST_RDONLY))return 8;
    const char *names[]={"system_b","system_ext_b","vendor_b","product_b"};
    unsigned seen=0;
    for(int i=0;i<16;i++){
        char path[96],name[64]={0};
        snprintf(path,sizeof path,"/sys/block/dm-%d/dm/name",i);
        int fd=open(path,O_RDONLY);
        if(fd<0)continue;
        if(read(fd,name,sizeof name-1)>0){
            name[strcspn(name,"\n")]=0;
            for(int j=0;j<4;j++)if(!strcmp(names[j],name))seen|=1u<<j;
        }
        close(fd);
    }
    if(seen!=15)return 12;
    dprintf(log,"<4>V18 CI DM NAMES OK\n");
    gid_t group;
    if(getgroups(1,&group)!=1||group!=3009||access("/dev/device-mapper",F_OK))return 9;
    if(mount("none","/sys/fs/cgroup","cgroup2",MS_NODEV|MS_NOEXEC|MS_NOSUID,"memory_recursiveprot")){dprintf(log,"<3>V18 second mount: %m\n");return 10;}
    if(check_group("system",0)||check_group("system",1000)||check_group("apps",10123))return 11;
    dprintf(log,"<4>V18 CI CGROUP MIGRATION OK\n");
    dprintf(log,"<4>init: V18 fixture reboot test\n");
    if(loopback(log))return 16;
    dprintf(log,"<4>V18 CI PID1 HANDOFF OK\n");
    reboot(RB_AUTOBOOT);
    return 7;
}


static int loopback(int log){
    FILE *dev=fopen("/sys/class/tty/ttyACM0/dev","r");
    unsigned ma,mi;
    if(!dev||fscanf(dev,"%u:%u",&ma,&mi)!=2)return 1;
    fclose(dev);
    if(mknod("/dev/testacm",S_IFCHR|0600,makedev(ma,mi)))return 2;
    int fd=open("/dev/testacm",O_RDWR|O_NONBLOCK|O_NOCTTY);
    struct termios t;
    if(fd<0||tcgetattr(fd,&t))return 3;
    cfmakeraw(&t);
    if(tcsetattr(fd,TCSANOW,&t))return 4;
    int bits=TIOCM_DTR;
    ioctl(fd,TIOCMBIS,&bits);
    dprintf(log,"<4>V18 token=CI_REDACTION_SENTINEL\n");
    dprintf(log,"<4>V18 POST_HANDOFF_CANARY\n");
    static char data[131072];
    size_t n=0;
    for(int i=0;i<200;i++){
        ssize_t r=read(fd,data+n,sizeof data-1-n);
        if(r>0)n+=r;
        if(strstr(data,"POST_HANDOFF_CANARY")){
            if(strstr(data,"CI_REDACTION_SENTINEL")||!strstr(data,"FLAME18 LIVE")||
               !strstr(data,"V18 PID1 exec"))return 5;
            close(fd);
            dprintf(log,"<4>V18 CI CDC ROUNDTRIP OK\n");
            return 0;
        }
        usleep(25000);
    }
    return 6;
}
