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
#include <sys/syscall.h>
#include <sys/wait.h>

static int sensorfd=-1;
static char last_sample[1024]="sensors=waiting";

static int readsys(const char *path,char *dst,size_t size) {
    int fd=open(path,O_RDONLY|O_CLOEXEC);
    if (fd<0) return 0;
    ssize_t n=read(fd,dst,size-1);
    close(fd);
    if(n<=0) return 0;
    dst[n]=0;
    dst[strcspn(dst,"\r\n")]=0;
    return 1;
}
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
static int touch_state(void) {
    glob_t g={0};
    int state=0;
    if(!glob("/sys/bus/spi/devices/spi*.*",0,NULL,&g)){
        for(size_t i=0;i<g.gl_pathc;i++){
            char path[512],compat[96];
            snprintf(path,sizeof path,"%s/of_node/compatible",g.gl_pathv[i]);
            if(!readsys(path,compat,sizeof compat)||strcmp(compat,"st,fts")) continue;
            snprintf(path,sizeof path,"%s/driver",g.gl_pathv[i]);
            state=access(path,F_OK)==0?2:1;
        }
    }
    globfree(&g);
    return state;
}

#include <linux/input.h>
#include <linux/android/binder.h>
#include <linux/android/binderfs.h>
#include <sched.h>
static unsigned contacts,peak,up,down,power,frames,lost;
static struct source {int fd,slot,mt;unsigned active;} inputs[32];
static int ninput;
static void event(struct source *s,const struct input_event *e){
    if(e->type==EV_ABS && e->code==ABS_MT_SLOT) s->slot=e->value;
    if(e->type==EV_ABS && e->code==ABS_MT_TRACKING_ID && (unsigned)s->slot<32){
        unsigned b=1u<<s->slot;
        if(e->value<0) s->active&=~b;
        else { if(!(s->active&b)) ++contacts; s->active|=b; }
        unsigned count=__builtin_popcount(s->active);
        if(count>peak) peak=count;
    }
    if(e->type==EV_SYN && e->code==SYN_REPORT && s->mt) ++frames;
    if(e->type==EV_SYN && e->code==SYN_DROPPED){++lost;s->active=0;}
    if(e->type==EV_KEY && e->value==1){
        if(e->code==KEY_VOLUMEUP) ++up;
        if(e->code==KEY_VOLUMEDOWN) ++down;
        if(e->code==KEY_POWER) ++power;
    }
}
static void poll_input(int discover){
    for(int i=0;i<32;i++){
        struct source *s=inputs+i;
        if(!s->fd){
            if(!discover) continue;
            char p[64]; snprintf(p,sizeof p,"/dev/input/event%d",i);
            int fd=open(p,O_RDONLY|O_NONBLOCK|O_CLOEXEC);
            if(fd<0) continue;
            s->fd=fd+1; ++ninput;
            struct input_absinfo a;
            s->mt=ioctl(fd,EVIOCGABS(ABS_MT_POSITION_X),&a)==0;
        }
        for(int j=0;j<16;j++){
            struct input_event ev[64];
            ssize_t n=read(s->fd-1,ev,sizeof ev);
            if(n<=0) break;
            for(size_t k=0;k<(size_t)n/sizeof *ev;k++) event(s,ev+k);
        }
    }
}
static int binder;
static unsigned cores;
static void basis(void){
    if(mkdir("/binderfs",0700)==0 && !mount("binder","/binderfs","binder",MS_NOSUID|MS_NOEXEC,NULL)){
        int ctl=open("/binderfs/binder-control",O_RDWR|O_CLOEXEC);
        struct binderfs_device d={.name="diagnostic"};
        if(ctl>=0 && !ioctl(ctl,BINDER_CTL_ADD,&d)){
            int fd=open("/binderfs/diagnostic",O_RDWR|O_CLOEXEC);
            struct binder_version v={0};
            if(fd>=0 && !ioctl(fd,BINDER_VERSION,&v)) binder=v.protocol_version;
            if(fd>=0) close(fd);
        }
        if(ctl>=0) close(ctl);
    }
    cpu_set_t all;
    if(sched_getaffinity(0,sizeof all,&all)) return;
    for(int i=0;i<32;i++) if(CPU_ISSET(i,&all)){
        cpu_set_t one; CPU_ZERO(&one); CPU_SET(i,&one);
        if(!sched_setaffinity(0,sizeof one,&one) && sched_getcpu()==i) cores|=1u<<i;
    }
    (void)sched_setaffinity(0,sizeof all,&all);
}
static int paths(const char *pattern){
    glob_t g={0};
    int n=glob(pattern,0,NULL,&g)==0 ? (int)g.gl_pathc : 0;
    globfree(&g);
    return n;
}
static void field(const char *p,char *dst,size_t size){
    if(!readsys(p,dst,size)) snprintf(dst,size,"NA");
    for(char *q=dst;*q;q++) if(*q==' '||*q=='\t') *q='_';
}
static void extras(char *out,size_t size){
    char hz[3][24],path[256],rtc[32],fb[32],bpp[16],online[32],idle[32],link[32],speed[32];
    for(int i=0;i<3;i++){
        snprintf(path,sizeof path,"/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq",(int[]){0,4,7}[i]);
        field(path,hz[i],24);
    }
    field("/sys/devices/system/cpu/online",online,sizeof online);
    field("/sys/devices/system/cpu/cpu0/cpuidle/state0/usage",idle,sizeof idle);
    field("/sys/class/rtc/rtc0/since_epoch",rtc,sizeof rtc);
    field("/sys/class/graphics/fb0/virtual_size",fb,sizeof fb);
    field("/sys/class/graphics/fb0/bits_per_pixel",bpp,sizeof bpp);
    field("/sys/class/udc/a600000.usb/current_speed",speed,sizeof speed);
    field("/sys/block/sda/size",link,sizeof link);
    snprintf(out,size,"cpu_mask=%x online=%s kHz=%s,%s,%s idle0=%s rtc=%s binder=%d fb=%sx%s usb_speed=%s sda_sectors=%s inputs=%d contacts=%u peak=%u frames=%u drops=%u vol_up=%u vol_down=%u power=%u wlan=%d bt=%d audio=%d camera=%d",
        cores,online,hz[0],hz[1],hz[2],idle,rtc,binder,fb,bpp,speed,link,ninput,contacts,peak,frames,lost,up,down,power,
        paths("/sys/class/net/wlan*"),paths("/sys/class/bluetooth/hci*"),paths("/sys/class/sound/card*"),paths("/sys/class/video4linux/video*"));
}

static void sample(int fd,const int *rc){
    char cap[24]="NA",volt[24]="NA",temp[24]="NA",path[512],type[64],buf[64],hot[48]="NA";
    glob_t g={0};
    int zones=0,peak=-100000;
    if(!glob("/sys/class/power_supply/*",0,NULL,&g)){
        for(size_t i=0;i<g.gl_pathc;i++){
            const char *base=g.gl_pathv[i];
            snprintf(path,sizeof path,"%s/type",base);
            if(!readsys(path,type,sizeof type)||strcmp(type,"Battery")) continue;
            snprintf(path,sizeof path,"%s/capacity",base); readsys(path,cap,sizeof cap);
            snprintf(path,sizeof path,"%s/voltage_now",base); readsys(path,volt,sizeof volt);
            snprintf(path,sizeof path,"%s/temp",base); readsys(path,temp,sizeof temp);
            break;
        }
    }
    globfree(&g);
    g=(glob_t){0};
    if(!glob("/sys/class/thermal/thermal_zone*",0,NULL,&g)){
        for(size_t i=0;i<g.gl_pathc;i++){
            snprintf(path,sizeof path,"%s/temp",g.gl_pathv[i]);
            if(!readsys(path,buf,sizeof buf)) continue;
            char *end;
            long t=strtol(buf,&end,10);
            if(end==buf||*end||t < -40000||t>150000) continue;
            zones++;
            if(t<=peak) continue;
            peak=(int)t;
            snprintf(path,sizeof path,"%s/type",g.gl_pathv[i]);
            if(!readsys(path,type,sizeof type)) strcpy(type,"unknown");
            for(char *p=type;*p;p++) if(*p==' ') *p='_';
            snprintf(hot,sizeof hot,"%.26s:%d",type,peak);
        }
    }
    globfree(&g);
    int ts=touch_state();
    char line[sizeof last_sample]={0}, detail[560],amps[24],status[32],full[24],design[24];
    extras(detail,sizeof detail);
    field("/sys/class/power_supply/max1720x/current_now",amps,sizeof amps);
    field("/sys/class/power_supply/max1720x/status",status,sizeof status);
    field("/sys/class/power_supply/max1720x/charge_full",full,sizeof full);
    field("/sys/class/power_supply/max1720x/charge_full_design",design,sizeof design);
    snprintf(line,sizeof line,"mods=%d,%d,%d,%d,%d bat_pct=%.12s uV=%.12s bat_dC=%.10s zones=%d hot_mC=%s touch=%s render=%s more=%d,%d,%d,%d uA=%s status=%s full_uAh=%s design_uAh=%s %s",
        rc[0],rc[1],rc[2],rc[3],rc[4],cap,volt,temp,zones,hot,
        ts==2?"bound":ts?"spi":"absent",access("/sys/class/drm/renderD128",F_OK)?"none":"present",rc[5],rc[6],rc[7],rc[8],amps,status,full,design,detail);
    if(write(fd,line,sizeof line)<0&&errno!=EAGAIN) _exit(2);
}
static void start_worker(void) {
    int fds[2];
    if(pipe2(fds,O_NONBLOCK|O_CLOEXEC)<0) return;
    pid_t pid=fork();
    if(pid==0){
        close(fds[0]);
        const char *names[]={"gpi","i2c-qcom-geni","max1720x_battery","qcom_tsens","spi-geni-qcom","qcom-cpufreq-hw","pm8941-pwrkey","rtc-pm8xxx","ftm5"};
        int rc[9]={-1,-1,-1,-1,-1,-1,-1,-1,-1};
        basis();
        for(int i=0;i<9;i++){
            rc[i]=load_module(names[i]);
            char note[96];
            snprintf(note,sizeof note,"module %s errno=%d",names[i],rc[i]);
            logline(note);
        }
        for(;;){ poll_input(1); sample(fds[1],rc); for(int j=0;j<100;j++){ poll_input(0); usleep(20000); } }
    }
    close(fds[1]);
    sensorfd=fds[0];
}
static void poll_worker(int tick) {
    static int last=-1;
    char line[sizeof last_sample];
    ssize_t n;
    while((n=read(sensorfd,line,sizeof line))==(ssize_t)sizeof line){
        memcpy(last_sample,line,sizeof line);
        last=tick;
    }
    if(n==0) strcpy(last_sample,"sensors=worker_exit");
    else if(last>=0&&tick-last>6) strcpy(last_sample,"sensors=stale");
}

static pid_t runprobe(const char *path) {
    pid_t pid=fork();
    if(pid==0){
        alarm(80);
        execl(path,path,(char*)NULL);
        _exit(127);
    }
    return pid;
}
static void result(pid_t *pid,const char *path,char *buf,size_t cap) {
    if (*pid>0) {
        int st=0;
        if(waitpid(*pid,&st,WNOHANG)>0) {
            *pid=-1;
            if(!WIFEXITED(st)||WEXITSTATUS(st)!=0){
                snprintf(buf,cap,"probe_failed=%s:%d",path,st);
                return;
            }
        }
    }
    if(strncmp(buf,"probe_failed=",13)) readsys(path,buf,cap);
}
#include "dashboard.h"
// ACK include/uapi/drm/msm_drm.h, DRM_IOCTL_MSM_GET_PARAM
static pid_t gpu8(void){
    pid_t pid=fork();
    if(pid)return pid;
    alarm(12);
    struct msm_query {uint32_t pipe,param;uint64_t value;uint32_t len,pad;} q={.pipe=0x10,.param=1};
    int id=-ENODEV;
    for(int i=128;i<136;i++){
        char node[64];snprintf(node,sizeof node,"/dev/dri/renderD%d",i);
        int fd=open(node,O_RDWR|O_CLOEXEC);
        if(fd<0)continue;
        int ret=ioctl(fd,_IOWR('d',0x40,struct msm_query),&q);
        id=ret?-errno:(int)q.value;
        close(fd);
        if(!ret)break;
    }
    FILE *out=fopen("/gpu.next","w");
    if(!out)_exit(1);
    fprintf(out,"gpu_id=%d\n",id);fclose(out);rename("/gpu.next","/gpu.result");_exit(0);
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
    start_worker();
    pid_t lp=0,bio=0,gpu=0;
    char gpu_result[96]="gpu_id=pending";
    char scan[2090]="lp=pending",android[128]="bionic=pending";
    int wd=-1, usb=0, tty=-1, previous=-2;
    for (int i=0; i<60; ++i) {
        if (wd<0) wd=open("/dev/watchdog0", O_WRONLY|O_CLOEXEC);
        if (wd>=0) must(ioctl(wd,WDIOC_KEEPALIVE,0));
        int count=guard();
        poll_worker(i);
        if(i>=6 && count>0 && lp==0) lp=runprobe("/lp-read");
        if(i>=5 && bio==0 && (!access("/binderfs/diagnostic",F_OK)||i>=15))
            bio=runprobe("/android-test");
        result(&lp,"/lp.result",scan,sizeof scan);
        result(&bio,"/bionic.result",android,sizeof android);
        if(i>=10 && !gpu && strstr(scan,"gpu_fw=0") && (!access("/dev/dri/renderD128",F_OK)||i>=25))gpu=gpu8();
        result(&gpu,"/gpu.result",gpu_result,sizeof gpu_result);
        if (count!=previous) {
            logline(count>0 ? "STORAGE_RO" : "STORAGE_PENDING");
            previous=count;
        }
        if (!usb) usb=bind_usb();
        char state[48];
        usb_state(state,sizeof state);
        if (i%5==0 || i==1) {
            char summary[256];
            snprintf(summary,sizeof summary,"v8 Linux %s | USB %s | sd=%d RO=%s | WDT=%s | reboot %ds",
                u.release,state,count,count>0?"yes":"pending",wd>=0?"active":"missing",60-i);
            logline(summary);
            logline(last_sample);
            logline(scan);if(strlen(scan)>800)logline(scan+800);if(strlen(scan)>1600)logline(scan+1600);logline(android);
            if (i>=10 && i<=60) logline("Try two-finger swipe, then tap Vol+ and Vol- once");
        }
        if(i>=4)show8(60-i,scan,last_sample,gpu_result);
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
            char msg[4096];
            int len=snprintf(msg,sizeof msg,"FLAME RAM kernel=%s usb=%s elapsed=%ds sd_nodes=%d ro=%s wdt=%s reboot_in=%ds %s %s %s %s\r\n",
                u.release,state,i,count,count>0?"verified":"pending",wd>=0?"active":"missing",60-i,last_sample,scan,android,gpu_result);
            if (write(tty,msg,len)<0 && errno!=EAGAIN) {close(tty); tty=-1;}
        }
        sleep(1);
    }
    logline("TIMER_REBOOT");
    stop();
}
