/* SPDX-License-Identifier: Apache-2.0 */
/* Explicit paired Flame manual SLPI contract. This separate asynchronous
 * service writes ONLY the authenticated SLPI state once, never stop/recovery
 * nor another remoteproc. Init does not wait for this syscall. */
#define _GNU_SOURCE
#include <linux/capability.h>
#include <signal.h>
#include <stdint.h>
#include <sys/statvfs.h>
#include <android/log.h>
#include "flame_slpi_contract.h"
#include "flame_early_decisions.h"
#define TAG "FlameSlpiStart"
/* Exact independent F15d vendor inventory. MDT PT_LOAD b02..b20 checked
 * against real file sizes; retain all stock b00..b22, b21/22 genuine zero. */
static const unsigned sizes[]={756,7624,10012,169100,2008112,1227252,158804,89420,82,55829,29248,458752,970354,354380,74940,28676,36864,52228,290108,5820,132,0,0};
static bool fw_one(int dir,const char *path,unsigned size){
 int fd=beneath(dir,path,O_PATH);if(fd<0)return false;
 struct stat s;struct statvfs f;
 bool ok=!fstat(fd,&s)&&!fstatvfs(fd,&f)&&
     flame_fw_meta(S_ISREG(s.st_mode),s.st_uid,s.st_gid,s.st_mode,(uint64_t)s.st_size,size,(f.f_flag&ST_RDONLY)!=0);
 close(fd);return ok;
}
static bool firmware_present(void){
 int root=open("/vendor",O_PATH|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);if(root<0)return false;
 struct statvfs f;struct statfs fs;bool ok=!fstatfs(root,&fs)&&fs.f_type==EXT4_SUPER_MAGIC&&
     !fstatvfs(root,&f)&&(f.f_flag&ST_RDONLY)&&fw_one(root,"firmware/slpi.mdt",8380);
 for(unsigned i=0;ok&&i<sizeof sizes/sizeof sizes[0];i++){
  char p[48];snprintf(p,sizeof p,"firmware/slpi.b%02u",i);ok=fw_one(root,p,sizes[i]);
 }
 close(root);return ok;
}
static bool enforcing(void){
 int fd=open("/sys/fs/selinux/enforce",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return false;
 char b[3];ssize_t n=read(fd,b,sizeof b);close(fd);
 return (n==1||(n==2&&b[1]=='\n'))&&b[0]=='1';
}
static bool no_caps(void){
 struct __user_cap_header_struct h={_LINUX_CAPABILITY_VERSION_3,0};
 struct __user_cap_data_struct d[2]={{0}};
 return !syscall(SYS_capget,&h,d)&&
 !(d[0].effective|d[0].permitted|d[0].inheritable|d[1].effective|d[1].permitted|d[1].inheritable);
}
static int stop(const char *why){
 __android_log_print(ANDROID_LOG_ERROR,TAG,"%s errno=%d; do not retry this boot",why,errno);return 1;
}
static struct flame_phase phase(void){
 return (struct flame_phase){paired(),prop_is(SEED_PROP,"1"),prop_is(HAL_RELEASE_PROP,"0"),prop_is(HAL_RELEASE_PROP,"1"),
  prop_is("sys.boot_completed","1"),prop_is(ATTEMPT_PROP,"1"),prop_is(BOOT_OK_PROP,"1"),prop_is(SAFE_SKIP_PROP,"1"),
  prop_is("init.svc.vendor.flame-slpi-start","stopped")};
}
static bool unattempted(void){struct flame_phase p=phase();return !p.attempted&&!p.boot_ok;}
static bool late_allowed(void){return flame_phase_allowed(phase(),true);}
/* Early worker can record safe_skip only AFTER genuine manual identity and
 * offline state are proved and only when no state write has ever been tried.
 * Late worker additionally requires normal init service state stopped. A
 * killed or hung early worker never implies safe_skip from absent properties. */
static int safe_skip(int root,bool late,const char *why){
 char b[32];
 bool id=identity(root),off=id&&!sys_leaf(root,SLPI_STATE,b,sizeof b,NULL)&&!strcmp(b,"offline");
 if(enforcing()&&flame_can_record_skip(phase(),late,id,off)&&!__system_property_set(SAFE_SKIP_PROP,"1"))
  __android_log_print(ANDROID_LOG_INFO,TAG,"definite no-write early skip; only baseline late start may be considered after stopped");
 return stop(why);
}
int main(int argc,char **argv){
 bool late=argc==2&&!strcmp(argv[1],"--late-baseline");
 if((argc!=1&&!late)||getuid()||geteuid()||getgid()||getegid()||!no_caps())return stop("service identity");
 struct sigaction sa={.sa_handler=SIG_DFL};sigset_t alrm;
 sigemptyset(&sa.sa_mask);sigemptyset(&alrm);sigaddset(&alrm,SIGALRM);
 if(sigaction(SIGALRM,&sa,NULL)||sigprocmask(SIG_UNBLOCK,&alrm,NULL))return stop("signal setup");
 alarm(15); /* No proof D-state cancellation; init uses asynchronous start only. */
 if(!enforcing()||!paired()||!unattempted()||(late&&!late_allowed()))return stop("Enforcing/pair/previous attempt");
 int root=sys_root();if(root<0)return stop("sysfs mount");
 struct stat read_st,write_st;char state[32];
 if(!identity(root)||sys_leaf(root,SLPI_STATE,state,sizeof state,&read_st)||strcmp(state,"offline"))
  return stop("effective manual marker and initial offline required");
 if(!flame_phase_allowed(phase(),late))return safe_skip(root,late,"early seed/release prerequisites not met");
 if(!firmware_present())return safe_skip(root,late,"exact original readonly firmware absent");
 int fd=beneath(root,SLPI_STATE,O_WRONLY);struct statfs fs;
 if(fd<0||fstat(fd,&write_st)||fstatfs(fd,&fs)||fs.f_type!=SYSFS_MAGIC||
    !S_ISREG(write_st.st_mode)||write_st.st_ino!=read_st.st_ino||write_st.st_dev!=read_st.st_dev)
  return safe_skip(root,late,"write fd not exact checked state inode");
 if(!enforcing()||!flame_phase_allowed(phase(),late)||!unattempted()||!identity(root)||
    sys_leaf(root,SLPI_STATE,state,sizeof state,&read_st)||strcmp(state,"offline")||
    read_st.st_ino!=write_st.st_ino||read_st.st_dev!=write_st.st_dev)return safe_skip(root,late,"conditions changed");
 if(__system_property_set(ATTEMPT_PROP,"1")||!prop_is(ATTEMPT_PROP,"1"))return stop("attempt record");
 /* Exactly one write. No retry even on EINTR/short/write failure. If a
  * late kernel completion occurs, the early listener is never re-enabled. */
 ssize_t n=write(fd,"start\n",6);int e=errno;close(fd);errno=e;
 if(n!=6)return stop("single SLPI start failed or ambiguous");
 if(!identity(root)||sys_leaf(root,SLPI_STATE,state,sizeof state,NULL)||strcmp(state,"running"))
  return stop("single start returned but not verified running");
 close(root);
 if(__system_property_set(BOOT_OK_PROP,"1"))return stop("boot ack publish");
 __android_log_print(ANDROID_LOG_INFO,TAG,late?"safe-skip baseline late SLPI restored; no listener startup":"one authenticated early SLPI start syscall completed; running verified");
 return 0;
}
