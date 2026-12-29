/* F5 full boot-verifier/RC action replay. Hardware and Android init actions
 * are explicitly mocked; synthetic timing and device metadata fixtures.
 * No hardware, no mount, no real property set, no DSP writes. */
#define _GNU_SOURCE 1
#include <assert.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/sysmacros.h>
#include <sys/xattr.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
#include <errno.h>
#include <limits.h>
#include <time.h>

enum scenario {COLD_OK, DIRECT_OK, INIT_DELAYED_OK, CARD_DELAYED_OK, NO_COLD_MARK, PIDFILE_DENIED,
 WRONG_SYSFS, STAGE8, UDEV_MODE_WRONG, APM_STALE_FACTORY, SPONTANEOUS_EARLY_APS, SOURCE_LOST, MOUNT_INVALID,
 RESTART_TIMEOUT, CLAIM_LOST, NUM_CASE};
static const char *names[]={"cold nominal", "ordinary nominal", "init action delayed", "card delayed", "F4-like unknown cold cause",
 "writepid absent", "kernel classnode differs", "degraded stage8", "ueventd permissions late",
 "HIDL factory never registers", "stock onrestart auto-APS before START", "persist lost after STOP", "wrong source flags",
 "new HAL timeout", "already consumed owner"};
static const char ST_PROP[]="vendor.flame.audio.persist_stage", COLD[]="ro.vendor.flame.audio.cold_missing_pid", PRI[]="vendor.flame.audio.primary_open_pid";
static const int OLD=123, NEW=45678; /* synthetic old/new PID identities */
static int mode_;static int64_t ms, stopms, startms, done_ms;
static char phase[32], inventory_data[1024];static int stop_count,start_count,ready_count;
static bool mounted,bound,abort_,finish_,proc_card,source_broken;
static int trace_count;
static int write_trace(const char *event) {
 if (mode_==COLD_OK) printf("[%8.3fs] %s\n",ms/1000.,event);
 trace_count++;return 0;
}
static bool astart(void){return startms>=0;}
static int old_reap_delay(void){return mode_==RESTART_TIMEOUT?60000:mode_==INIT_DELAYED_OK?4000:400;}
static bool old_exited(void){return stopms>=0 && ms>=stopms+old_reap_delay();}
static bool new_started(void){return old_exited() && ms>=stopms+old_reap_delay()+350;}
static int real_pid(void){return new_started()?NEW:OLD;}
static bool current_owner_ready(void) {return mode_!=CLAIM_LOST;}
static int primary_pid(void){
 if(mode_==DIRECT_OK)return OLD;
 if(!astart()||!new_started())return 0;
 // Models the actual stock graph's automatic start creating only the service.
 // New HIDL factory availability is intentionally distinct from existence.
 if(mode_==APM_STALE_FACTORY||mode_==SPONTANEOUS_EARLY_APS)return 0;
 return ms>=startms+3000 ? NEW:0;
}
static void action_stage(const char *next) {
 if (!strcmp(next,"recovery_stop")){stop_count++;stopms=ms;write_trace("PID1 fixed stop audioserver queued");}
 if (!strcmp(next,"recovery_start")){start_count++;startms=ms;write_trace("PID1 fixed start audioserver queued");}
 if (!strcmp(next,"ready")){ready_count++;write_trace("READY: releases original owner gate");}
}
int __system_property_get(const char*k,char*b) {
 int n=0;
 if(!strcmp(k,ST_PROP))return strcpy(b,phase),strlen(b);
 if(!strcmp(k,COLD)&&mode_!=DIRECT_OK&&mode_!=NO_COLD_MARK)n=OLD;
 if(!strcmp(k,PRI))n=primary_pid();
 return n?snprintf(b,96,"%d",n):(b[0]=0,0);
}
int __system_property_set(const char*k,const char*v) {
 assert(!strcmp(k,ST_PROP)); assert(strlen(v)<sizeof(phase)); strcpy(phase,v);write_trace(v);action_stage(v);return 0;
}
static bool card_live(void){return ms>=(mode_==CARD_DELAYED_OK?159000:108500);}
static const char *nodepaths[]={"/dev/snd/controlC0","/dev/snd/pcmC0D42c","/dev/msm_audio_cal","/dev/msm_cirrus_playback"};
static const char *classpaths[]={"/sys/class/sound/controlC0","/sys/class/sound/pcmC0D42c","/sys/class/misc/msm_audio_cal","/sys/class/misc/msm_cirrus_playback"};
static const char *actualpaths[]={"/sys/devices/platform/sound/sound/card0/controlC0","/sys/devices/platform/sound/sound/card0/pcmC0D42c","/sys/devices/platform/sound/misc/msm_audio_cal","/sys/devices/platform/sound/misc/msm_cirrus_playback"};
static int mains[]={116,116,10,10},minors[]={8,42,270,269}; // capture minor dynamic; model placeholder 42, not a real claim.
#define ROOT_ "/mnt/vendor/persist"
#define SOURCE_ "/mnt/vendor/flame-persist-ro"
static bool starts(const char *p,const char*s){return !strncmp(p,s,strlen(s));}
static bool ends(const char*p,const char*s){return strlen(p)>=strlen(s)&&!strcmp(p+strlen(p)-strlen(s),s);}
static void setstat(struct stat*s,mode_t kind,dev_t dev,ino_t ino) {
 memset(s,0,sizeof(*s));s->st_mode=kind;s->st_dev=dev;s->st_ino=ino;s->st_nlink=1;
}
static int fake_lstat(const char*p,struct stat*s) {
 if(!strcmp(p,"/dev/block/sda2")){setstat(s,S_IFBLK|0600,0,10);s->st_rdev=makedev(8,2);return 0;}
 if(!strcmp(p,"/persist")){setstat(s,S_IFLNK|0777,2,11);return 0;}
 if(!strcmp(p,SOURCE_)){if(!mounted){errno=ENOENT;return -1;}setstat(s,S_IFDIR|0755,makedev(8,2),12);return 0;}
 if(ends(p,"/audio.cal")&&(starts(p,SOURCE_)||starts(p,ROOT_))){
  if(!mounted||(starts(p,ROOT_)&&!bound)||source_broken){errno=ENOENT;return -1;}
  setstat(s,S_IFREG|0660,makedev(8,2),173);s->st_size=32;return 0;
 }
 if(!strcmp(p,SOURCE_ "/audio")||!strcmp(p,ROOT_ "/audio")){
  if(!mounted&&starts(p,SOURCE_)){errno=ENOENT;return -1;}
  setstat(s,S_IFDIR|0755,starts(p,SOURCE_)||bound?makedev(8,2):2,172);return 0;
 }
 if(starts(p,"/mnt")){setstat(s,S_IFDIR|0755,2,21);return 0;}
 for(int i=0;i<4;i++)if(!strcmp(p,nodepaths[i])){
  if(!card_live()){errno=ENOENT;return -1;}
  setstat(s,S_IFCHR|((mode_==UDEV_MODE_WRONG&&i==1)?0600:0660),2,30+i);
  s->st_uid=1000;s->st_gid=1005;s->st_rdev=makedev(mains[i],minors[i]);return 0;
 }
 errno=ENOENT;return -1;
}
static char*fake_realpath(const char*p,char*r){
 if(!strcmp(p,"/dev/block/platform/soc/1d84000.ufshc/by-name/persist"))return strcpy(r,"/dev/block/sda2");
 if(!strcmp(p,"/persist"))return strcpy(r,ROOT_);
 if(!strcmp(p,"/sys/class/sound/card0"))return card_live()?strcpy(r,mode_==WRONG_SYSFS?"/sys/devices/platform/other/card0":"/sys/devices/platform/sound/sound/card0"):NULL;
 for(int i=0;i<4;i++)if(!strcmp(p,classpaths[i]))return card_live()?strcpy(r,actualpaths[i]):NULL;
 if(starts(p,"/mnt"))return strcpy(r,p);
 errno=ENOENT;return NULL;
}
static int fake_statfs(const char*p,struct statfs*t){assert(!strcmp(p,"/mnt"));memset(t,0,sizeof(*t));t->f_type=0x01021994;return 0;}
static char content[128];
static FILE *memfile(const char*s){assert(strlen(s)<sizeof(content));strcpy(content,s);return fmemopen(content,strlen(content),"r");}
static FILE *fake_fopen(const char*p,const char*m) {
 (void)m;
 if(!strcmp(p,"/proc/self/mountinfo")){
  strcpy(inventory_data,"1 0 0:2 / /mnt rw,relatime shared:5 - tmpfs tmpfs rw,seclabel\n");
  if(mounted)strcat(inventory_data,mode_==MOUNT_INVALID?"2 1 8:2 / /mnt/vendor/flame-persist-ro rw,nosuid,nodev,noexec,noatime shared:50 - ext4 /dev/block/sda2 rw,seclabel,norecovery\n":"2 1 8:2 / /mnt/vendor/flame-persist-ro ro,nosuid,nodev,noexec,noatime shared:50 - ext4 /dev/block/sda2 ro,seclabel,norecovery\n");
  if(bound)strcat(inventory_data,"3 1 8:2 /audio /mnt/vendor/persist/audio ro,nosuid,nodev,noexec,noatime shared:51 - ext4 /dev/block/sda2 ro,seclabel,norecovery\n");
  return fmemopen(inventory_data,strlen(inventory_data),"r");
 }
 if(!strcmp(p,"/sys/fs/selinux/enforce")||!strcmp(p,"/sys/class/block/sda2/ro"))return memfile("1\n");
 if(!strcmp(p,"/sys/class/block/sda2/uevent"))return memfile("PARTNAME=persist\n");
 if(!strcmp(p,"/sys/class/block/sda2/dev"))return memfile("8:2\n");
 int rn;
 if(sscanf(p,"/sys/class/remoteproc/remoteproc%d/",&rn)==1 && rn>=0 && rn<4){
    static const char*nn[]={"slpi\n","modem\n","cdsp\n","adsp\n"};
    if(ends(p,"/name"))return memfile(nn[rn]);
    if(ends(p,"/state"))return memfile(ms>107534?"running\n":"offline\n");
 }
 if(!strcmp(p,"/sys/module/snd_soc_sm8250/parameters/flame_r9_stage"))return memfile(card_live()?(mode_==STAGE8?"8\n":"7\n"):"2\n");
 if(!strcmp(p,"/sys/module/snd_soc_sm8250/parameters/flame_r9_errno"))return memfile(mode_==STAGE8?"-5\n":"0\n");
 if(!strcmp(p,"/sys/module/flame_audio_owner/parameters/normal_init"))return memfile(current_owner_ready()?"unarmed\n":"consumed\n");
 if(!strcmp(p,"/sys/devices/platform/sound/sound/card0/id"))return memfile(card_live()?"GooglePixel4\n":"");
 for(int i=0;i<4;i++)if(starts(p,actualpaths[i])&&ends(p,"/dev")){
  char b[32];snprintf(b,sizeof(b),"%d:%d\n",mains[i],minors[i]);return memfile(b);
 }
 fprintf(stderr,"Unexpected fopen %s\n",p);return NULL;
}
static DIR*fake_opendir(const char*p){assert(starts(p,"/mnt/vendor"));return opendir("./empty");}
static ssize_t label_(const char *label,void*out,size_t n){size_t len=strlen(label)+1;assert(len<=n);memcpy(out,label,len);return len;}
static ssize_t fake_lgetxattr(const char*p,const char*k,void*out,size_t n){assert(ends(p,"/audio.cal")&&!strcmp(k,"security.selinux"));return label_("u:object_r:persist_audio_file:s0",out,n);}
static int fake_open(const char*p,int f,...){(void)f;assert(!strcmp(p,"/dev/flame-audio-hal-owner.pid"));return mode_==PIDFILE_DENIED?(errno=EACCES,-1):404;}
static ssize_t fake_fgetxattr(int fd,const char*k,void*out,size_t n){assert(fd==404&&!strcmp(k,"security.selinux"));return label_("u:object_r:vendor_flame_audio_hal_pidfile:s0",out,n);}
static int fake_fstat(int fd,struct stat*s){assert(fd==404);setstat(s,S_IFREG|0600,2,450);s->st_size=new_started()?5:3;return 0;}
static ssize_t fake_read(int fd,void*p,size_t n){assert(fd==404&&n>=6);return snprintf(p,n,"%d",real_pid());}
static int fake_close(int fd){assert(fd==404||fd==OLD||fd==NEW);return 0;}
static long fake_syscall(long sys,...){assert(sys==__NR_pidfd_open);va_list ap;va_start(ap,sys);int p=va_arg(ap,int);va_end(ap);assert(p==OLD||p==NEW);return p;}
static int fake_poll(struct pollfd*f,nfds_t n,int t){assert(n==1&&t==0);if(f->fd==OLD&&old_exited()){f->revents=POLLIN;return 1;}return 0;}
static int fake_clock(clockid_t c,struct timespec*t){assert(c==CLOCK_BOOTTIME);t->tv_sec=ms/1000;t->tv_nsec=ms%1000*1000000;return 0;}
static unsigned fake_sleep(unsigned sec){ms+=sec*1000u;return 0;}
static int fake_nanosleep(const struct timespec*t,struct timespec*r){(void)r;ms+=t->tv_sec*1000+t->tv_nsec/1000000; if(mode_==SOURCE_LOST&&stop_count)source_broken=true;return 0;}
#define lstat fake_lstat
#define realpath fake_realpath
#define statfs(...) fake_statfs(__VA_ARGS__)
#define fopen fake_fopen
#define opendir fake_opendir
#define lgetxattr fake_lgetxattr
#define open fake_open
#define fgetxattr fake_fgetxattr
#define fstat fake_fstat
#define read fake_read
#define close fake_close
#define syscall fake_syscall
#define poll fake_poll
#define clock_gettime fake_clock
#define sleep fake_sleep
#define nanosleep fake_nanosleep
#define main realverifier
#include "flame_audio_persist_check.c"
#undef main
#undef statfs
/* Avoid changing the production state transitions. Simulate init's literal
 * queued actions from the frozen RC and explicit watchdog paths. */
static int callback(const char *p){char *av[]={"check",(char*)p};return realverifier(2,av);}
static void run_board(int s,const char*want,int wantstop,int wantstart){
 mode_=s;ms=105000;stopms=startms=-1;stop_count=start_count=ready_count=trace_count=0;
 mounted=bound=abort_=finish_=proc_card=source_broken=false;phase[0]=0;
 assert(callback("pre")==0&&!strcmp(phase,"mount")); mounted=true;write_trace("read-only ext4 source mounted");
 int r=callback("source");
 if(s==MOUNT_INVALID){assert(r!=0);goto done;}
 assert(r==0&&!strcmp(phase,"bind"));bound=true;write_trace("read-only original audio subtree bound");
 assert(callback("bound")==0&&!strcmp(phase,"verified_hold"));
 (void)callback("cycle");
 if(!strcmp(phase,"recovery_stop")){
  // Frozen RC watcher runs on service termination; no second stop.
  abort_=true;(void)callback("aborted");++start_count; write_trace("abort watcher: restore audioserver only");
 }
 if(!strcmp(phase,"recovery_start")){finish_=true;(void)callback("finish");}
done:
 assert(!strcmp(phase,want)&&stop_count==wantstop&&start_count==wantstart);
 assert(ready_count==(!strcmp(want,"ready")));
 done_ms=ms;
 // Intentionally no 'physical audio pass' here.
 printf("PASS %-42s terminal=%-10s stop/start=%d/%d time=%.3fs\n",names[s],phase,stop_count,start_count,done_ms/1000.);
}
int main(void) {
 run_board(COLD_OK,"ready",1,1);run_board(DIRECT_OK,"ready",0,0);
 run_board(INIT_DELAYED_OK,"ready",1,1);run_board(CARD_DELAYED_OK,"ready",1,1);
 run_board(NO_COLD_MARK,"blocked",0,0);run_board(PIDFILE_DENIED,"blocked",0,0);
 run_board(WRONG_SYSFS,"blocked",0,0);run_board(STAGE8,"blocked",0,0);
 run_board(UDEV_MODE_WRONG,"blocked",0,0);run_board(APM_STALE_FACTORY,"blocked",1,1);
 run_board(SPONTANEOUS_EARLY_APS,"blocked",1,1);run_board(SOURCE_LOST,"blocked",1,1);
 run_board(MOUNT_INVALID,"mount",0,0);run_board(RESTART_TIMEOUT,"blocked",1,1);
 run_board(CLAIM_LOST,"blocked",0,0);
 printf("%d full production verifier replays; all negative assumptions fail closed. Runtime simulation, not device evidence.\n",NUM_CASE);
 return 0;
}
