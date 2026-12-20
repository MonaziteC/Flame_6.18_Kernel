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
static char boot_id[37];
static void read_boot_id(void) {
    char raw[38];
    int fd=open("/proc/sys/kernel/random/boot_id",O_RDONLY|O_CLOEXEC);
    if(fd<0)return;
    ssize_t n=read(fd,raw,sizeof raw);close(fd);
    if(n!=37 || raw[36]!='\n')return;
    for(int i=0;i<36;i++){
        if(i==8||i==13||i==18||i==23){if(raw[i]!='-')return;}
        else if(!((raw[i]>='0'&&raw[i]<='9')||(raw[i]>='a'&&raw[i]<='f')))return;
    }
    memcpy(boot_id,raw,36);
}
static int bind_usb(void) {
    glob_t g = {0};
    int rc=glob("/sys/class/udc/*",0,NULL,&g);
    if (rc==GLOB_NOMATCH) return 0;
    if (rc || g.gl_pathc!=1) stop();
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
    char args[48]={0};
    if(boot_id[0] && !strcmp(name,"boot_watch"))
        snprintf(args,sizeof args,"runid=%s",boot_id);
    int rc=syscall(SYS_finit_module,fd,args,0);
    int err=rc<0?errno:0;
    close(fd);
    return err;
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
        snprintf(s,sizeof s,"V18 watchdog0 %s=%s",fields[i],buf);logline(s);
    }
}
// No helper survives the handoff. Capture only the early first-stage log.
static void finish_console(int bound){
    int serial=bound?open("/dev/ttyGS0",O_RDWR|O_NONBLOCK|O_NOCTTY|O_CLOEXEC):-1;
    if(serial>=0){
        struct termios t;
        if(!tcgetattr(serial,&t)){cfmakeraw(&t);tcsetattr(serial,TCSANOW,&t);}
        // The early CDC port is unauthenticated: send no kernel or Android logs.
        // The per-boot nonce binds later, authorized ADB reads to this exact boot.
        for(int i=0;i<20;i++){
            if(boot_id[0])dprintf(serial,"FLAME18 RUN %s\r\n",boot_id);
            dprintf(serial,"FLAME18 EARLY_END Android controls USB after handoff\r\n");
            usleep(250000);
        }
        close(serial);
    }
    if(bound)put("UDC","\n"); // configfs removes the gadget from the UDC
    if(unlink("configs/c.1/acm.usb0")||rmdir("functions/acm.usb0")||
       rmdir("configs/c.1")||rmdir("strings/0x409"))logline("V18 configfs cleanup incomplete");
    must(chdir("/"));
    if(rmdir("/sys/kernel/config/usb_gadget/flame"))logline("V18 gadget directory retained");
    if(umount("/sys/kernel/config"))logline("V18 configfs mount retained");
    logline("V18 early capture closed");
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

    read_boot_id();
    wdt_state();

    int usb=0,stable=0,prev=-1;
    for(int i=0;i<90;i++){
        int count=guard();
        if(!usb)usb=bind_usb();
        stable=(count>0&&count==prev)?stable+1:0;prev=count;
        if(stable>=4 && i>=7)break;
        sleep(1);
    }
    if(stable<4){logline("V18 no stable read-only storage");stop();}

#ifdef FLAME_SECURITY_BUILTIN
    const char *mods[]={"i2c-qcom-geni","max1720x_battery","qcom_tsens","qcom-cpufreq-hw","pm8941-pwrkey","rtc-pm8xxx","ftm5",NULL};
    logline(access("/dev/qseecom",F_OK)?"V18 qseecom pending":"V18 qseecom present");
    logline(access("/dev/ion",F_OK)?"V18 ion pending":"V18 ion present");
#else
    const char *mods[]={"gpi","i2c-qcom-geni","max1720x_battery","qcom_tsens","spi-geni-qcom","citadel-spi","qcom-cpufreq-hw","pm8941-pwrkey","rtc-pm8xxx","ftm5",NULL};
#endif
    for(int i=0;mods[i];i++)if(load_module(mods[i]))logline(mods[i]);
    logline(access("/sys/class/citadel/citadel0",F_OK)?"V18 citadel0 pending":"V18 citadel0 present");
    if(guard()!=prev)stop();
    wdt_state();
    logline("V18 storage protected, entering mount stage");
    if(load_module("boot_watch"))logline("V18 observer unavailable");
    finish_console(usb);
    sleep(3);
    execl("/mount-android","/mount-android",(char*)NULL);
    stop();
}
