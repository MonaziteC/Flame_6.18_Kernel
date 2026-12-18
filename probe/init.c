// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/reboot.h>
#include <sys/utsname.h>
#include <linux/fs.h>
#include <linux/watchdog.h>
#include <termios.h>
#include <time.h>

static void logline(const char *msg) {
    int fd=open("/dev/kmsg", O_WRONLY|O_CLOEXEC);
    if (fd>=0) { dprintf(fd,"<5>FLAME-PROBE %s\n",msg); close(fd); }
}
static _Noreturn void stop(void) {
    reboot(RB_AUTOBOOT);
    for (;;) sleep(1);
}
static void must(int result) { if (result < 0) stop(); }
static void put(const char *path, const char *value) {
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    must(fd);
    if (write(fd, value, strlen(value)) != (ssize_t)strlen(value)) stop();
    close(fd);
}
static int guard(void) {
    glob_t g = {0};
    int rc = glob("/sys/class/block/sd*", 0, NULL, &g);
    if (rc == GLOB_NOMATCH) return 0;
    if (rc) stop();
    int n = 0;
    for (size_t i=0; i<g.gl_pathc; ++i) {
        char dev[128];
        const char *base = strrchr(g.gl_pathv[i], '/');
        if (!base || snprintf(dev, sizeof dev, "/dev%s", base) >= (int)sizeof dev) stop();
        int fd = open(dev, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd<0 && (errno==ENOENT || errno==ENXIO)) { n=-1; continue; }
        must(fd);
        int one=1, ro=0;
        must(ioctl(fd, BLKROSET, &one));
        must(ioctl(fd, BLKROGET, &ro));
        if (!ro) stop();
        if (n>=0) ++n;
        close(fd);
    }
    globfree(&g);
    return n;
}
static char statefile[256];
static int bind_usb(void) {
    glob_t g = {0};
    int rc=glob("/sys/class/udc/*",0,NULL,&g);
    if (rc==GLOB_NOMATCH) return 0;
    if (rc || g.gl_pathc!=1) stop();
    snprintf(statefile,sizeof statefile,"%s/state",g.gl_pathv[0]);
    put("UDC",strrchr(g.gl_pathv[0],'/')+1);
    globfree(&g);
    return 1;
}
#include <sys/syscall.h>
#include <sys/wait.h>

static int load_module(const char *name) {
    char path[128];
    snprintf(path,sizeof path,"/drivers/%s.ko",name);
    int fd=open(path,O_RDONLY|O_CLOEXEC);
    if(fd<0) return errno;
    int rc=syscall(SYS_finit_module,fd,"",0);
    int err=rc<0?errno:0;
    close(fd);
    return err;
}

static int wanted(const char *s){
    const char *keys[]={"V12 ","V11 ","V10 ","V9 ","FLAME-PROBE","init: ","linker: ","SELinux: ","apexd: ","CANNOT LINK","Attempted to kill init","Kernel panic","Fatal signal","SIGABRT","avc:  denied","reboot: ","init[1]","Bionic","libc: ","Watchdog","watchdog: ","[pid: 1]",NULL};
    const char *skip[]={"serialno","bootconfig","command line","cmdline","password","token=","androidboot.","/data/user/",NULL};
    for(int i=0;skip[i];i++)if(strstr(s,skip[i]))return 0;
    for(int i=0;keys[i];i++)if(strstr(s,keys[i]))return 1;
    return 0;
}
static void previous(int serial){
    if(mkdir("/previous",0700)&&errno!=EEXIST)return;
    if(mount("pstore","/previous","pstore",MS_RDONLY|MS_NOSUID|MS_NOEXEC|MS_NODEV,NULL))return;
    glob_t g={0};
    if(!glob("/previous/*-ramoops-*",0,NULL,&g)){
        for(size_t i=0;i<g.gl_pathc;i++){
            const char *path=g.gl_pathv[i];
            if(!strstr(path,"/console-")&&!strstr(path,"/dmesg-"))continue;
            int fd=open(path,O_RDONLY|O_NOFOLLOW);if(fd<0)continue;
            static char b[300000];ssize_t n=read(fd,b,sizeof b-1);close(fd);
            if(n<=0)continue;
            b[n]=0;
            char *mark=strstr(b,"PID1 exec /system/bin/init selinux_setup");
            if(!mark)continue;
            int count=0;
            for(char *p=strtok(mark,"\n");p&&count<32;p=strtok(NULL,"\n")){
                if(wanted(p)){dprintf(serial,"FLAME12 previous %.440s\r\n",p);count++;}
            }
        }
    }
    globfree(&g);umount("/previous");
}
static void wdt_state(void){
    const char *fields[]={"identity","state","timeout","timeleft","bootstatus",NULL};
    for(int i=0;fields[i];i++){
        char path[120],buf[65],s[128];
        snprintf(path,sizeof path,"/sys/class/watchdog/watchdog0/%s",fields[i]);
        int fd=open(path,O_RDONLY|O_CLOEXEC);
        if(fd<0)continue;
        ssize_t n=read(fd,buf,sizeof buf-1);close(fd);
        if(n<=0)continue;
        buf[n]=0;buf[strcspn(buf,"\n")]=0;
        snprintf(s,sizeof s,"V12 watchdog0 %s=%s",fields[i],buf);logline(s);
    }
}
static void relay(void){
    int k=open("/dev/kmsg",O_RDONLY|O_NONBLOCK);
    if(k<0)_exit(1);
    int serial=-1,old=0,stage=0;
    char buf[4096],last[500]="V12 preparing Android root";
    for(int tick=0;tick<9000;tick++){
        if(serial<0){
            serial=open("/dev/ttyGS0",O_RDWR|O_NONBLOCK|O_NOCTTY);
            if(serial>=0){struct termios t;if(!tcgetattr(serial,&t)){cfmakeraw(&t);tcsetattr(serial,TCSANOW,&t);}}
        }
        if(!old&&serial>=0&&tick>=35){previous(serial);old=1;}
        if(stage<2){
            char exe[256],args[256];
            ssize_t n=readlink("/proc/1/exe",exe,sizeof exe-1);
            if(n>0){
                exe[n]=0;
                if(strstr(exe,"/system/bin/init")){
                    int fd=open("/proc/1/cmdline",O_RDONLY);ssize_t m=read(fd,args,sizeof args-1);close(fd);
                    if(m>0){
                        for(int a=0;a<m;a++)if(!args[a])args[a]=' ';
                        args[m]=0;
                        int next=strstr(args,"second_stage")?2:1;
                        if(next>stage){
                            stage=next;
                            snprintf(last,sizeof last,"V12 observed PID1 /system/bin/init %s",stage==2?"second_stage":"exec");
                            if(serial>=0)dprintf(serial,"FLAME12 %s\r\n",last);
                        }
                    }
                }
            }
        }
        for(int j=0;j<200;j++){
            ssize_t n=read(k,buf,sizeof buf-1);if(n<=0)break;
            buf[n]=0;char *s=strchr(buf,';');if(!s)continue;
            s++;s[strcspn(s,"\r\n")]=0;
            if(!wanted(s))continue;
            snprintf(last,sizeof last,"%.490s",s);
            if(serial>=0&&dprintf(serial,"FLAME12 %s\r\n",last)<0){close(serial);serial=-1;}
        }
        if(serial>=0&&tick%50==0&&dprintf(serial,"FLAME12 stage=%d last=%s\r\n",stage,last)<0){close(serial);serial=-1;}
        usleep(20000);
    }
    _exit(0);
}
int main(void) {
    if (getpid()!=1) return 1;
    signal(SIGPIPE,SIG_IGN);
    must(mount("devtmpfs","/dev","devtmpfs",MS_NOSUID,NULL));
    must(mount("proc","/proc","proc",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
    must(mount("sysfs","/sys","sysfs",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL));
    must(mount("configfs","/sys/kernel/config","configfs",0,NULL));
    must(chdir("/sys/kernel/config/usb_gadget"));
    must(mkdir("flame",0700));
    must(chdir("flame"));
    put("idVendor","0x0525");
    put("idProduct","0xa4a7");
    put("bDeviceClass","0x02");
    put("bDeviceSubClass","0x02");
    put("bDeviceProtocol","0x00");
    must(mkdir("strings/0x409",0700));
    put("strings/0x409/manufacturer","Flame Lab");
    put("strings/0x409/product","Pixel 4 boot console");
    put("strings/0x409/serialnumber","FLAME-RAM-03");
    must(mkdir("configs/c.1",0700));
    must(mkdir("functions/acm.usb0",0700));
    must(symlink("/sys/kernel/config/usb_gadget/flame/functions/acm.usb0","configs/c.1/acm.usb0"));
    struct utsname u;
    must(uname(&u));
    logline("PID1_READY");
    if(load_module("boot_watch"))logline("V12 observer unavailable");
    wdt_state();

    int usb=0,stable=0,prev=-1;
    for(int i=0;i<90;i++){
        int count=guard();
        if(!usb)usb=bind_usb();
        stable=(count>0&&count==prev)?stable+1:0;prev=count;
        if(stable>=4 && i>=7)break;
        sleep(1);
    }
    if(stable<4){logline("V12 no stable read-only storage");stop();}
    if(usb&&fork()==0)relay();
    const char *mods[]={"gpi","i2c-qcom-geni","max1720x_battery","qcom_tsens","spi-geni-qcom","qcom-cpufreq-hw","pm8941-pwrkey","rtc-pm8xxx","ftm5",NULL};
    for(int i=0;mods[i];i++)if(load_module(mods[i]))logline(mods[i]);
    if(guard()!=prev)stop();
    wdt_state();
    logline("V12 storage protected, entering mount stage");
    must(chdir("/"));
    execl("/mount-android","/mount-android",(char*)NULL);
    stop();
}
