// CI only. This executable is never included in the phone images.
#define _GNU_SOURCE
#include <stdio.h>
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
int main(int argc,char **argv){
    int log=open("/dev/kmsg",O_WRONLY);
    if(getpid()!=1||argc!=2||strcmp(argv[1],"selinux_setup"))return 1;
    char buf[2048]={0};int f=open("/vendor/etc/fstab.sm8150",O_RDONLY);
    if(read(f,buf,sizeof buf-1)<=0||strstr(buf,"formattable")||!strstr(buf,"system_ext"))return 2;
    struct statfs st;
    if(statfs("/data",&st)||st.f_type!=TMPFS_MAGIC||statfs("/metadata",&st)||st.f_type!=TMPFS_MAGIC)return 3;
    struct statvfs v;
    if(statvfs("/system",&v)||!(v.f_flag&ST_RDONLY)||statvfs("/vendor",&v)||!(v.f_flag&ST_RDONLY))return 4;
    if(ioctl(-1,BLKROSET,NULL)!=-1||errno!=EPERM)return 5;
    if(access("/mnt/firmware/qcom/a640_gmu.bin",R_OK))return 6;
    if(statvfs("/",&v)||!(v.f_flag&ST_RDONLY))return 8;
    gid_t group;
    if(getgroups(1,&group)!=1||group!=3009||access("/dev/device-mapper",F_OK))return 9;
    dprintf(log,"<4>init: V12 fixture reboot test\n");
    dprintf(log,"<4>V12 CI PID1 HANDOFF OK\n");
    reboot(RB_AUTOBOOT);
    return 7;
}
