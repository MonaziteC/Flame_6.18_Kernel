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
static void stop(void) {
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
static void usb_state(char *buf, size_t size) {
    int fd=open(statefile,O_RDONLY|O_CLOEXEC);
    ssize_t n=fd<0 ? -1 : read(fd,buf,size-1);
    if (fd>=0) close(fd);
    if (n<=0) { snprintf(buf,size,"waiting"); return; }
    buf[n]=0;
    buf[strcspn(buf,"\r\n")]=0;
}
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
    put("strings/0x409/product","Pixel 4 RAM diagnostics");
    put("strings/0x409/serialnumber","FLAME-RAM-03");
    must(mkdir("configs/c.1",0700));
    must(mkdir("functions/acm.usb0",0700));
    must(symlink("/sys/kernel/config/usb_gadget/flame/functions/acm.usb0","configs/c.1/acm.usb0"));
    struct utsname u;
    must(uname(&u));
    logline("PID1_READY");
    int wd=-1, usb=0, tty=-1, previous=-2;
    for (int i=0; i<120; ++i) {
        if (wd<0) wd=open("/dev/watchdog0", O_WRONLY|O_CLOEXEC);
        if (wd>=0) must(ioctl(wd,WDIOC_KEEPALIVE,0));
        int count=guard();
        if (count!=previous) {
            logline(count>0 ? "STORAGE_RO" : "STORAGE_PENDING");
            previous=count;
        }
        if (!usb) usb=bind_usb();
        char state[48];
        usb_state(state,sizeof state);
        if (i%5==0 || i==1) {
            char summary[256];
            snprintf(summary,sizeof summary,"v3 Linux %s | USB %s | sd=%d RO=%s | WDT=%s | reboot %ds",
                u.release,state,count,count>0?"yes":"pending",wd>=0?"active":"missing",120-i);
            logline(summary);
        }
        if (usb && tty<0) {
            tty=open("/dev/ttyGS0",O_RDWR|O_NONBLOCK|O_NOCTTY);
            if (tty>=0) {
                struct termios t;
                if (tcgetattr(tty,&t)==0) {
                    cfmakeraw(&t);
                    tcsetattr(tty,TCSANOW,&t);
                }
            }
        }
        if (tty>=0) {
            char msg[384];
            int len=snprintf(msg,sizeof msg,"FLAME RAM kernel=%s usb=%s elapsed=%ds sd_nodes=%d ro=%s wdt=%s reboot_in=%ds\r\n",
                u.release,state,i,count,count>0?"verified":"pending",wd>=0?"active":"missing",120-i);
            if (write(tty,msg,len)<0 && errno!=EAGAIN) {close(tty); tty=-1;}
        }
        sleep(1);
    }
    logline("TIMER_REBOOT");
    stop();
}
