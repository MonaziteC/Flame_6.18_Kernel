/* SPDX-License-Identifier: BSD-3-Clause
 * CHRE-only link surface. Real transport is the pinned Qualcomm SDK.
 * Its generated internal stubs use renamed symbols; only the host daemon
 * sees these three wrappers. Never manufacture ACK, handle, hub or sample. */
#define _GNU_SOURCE
#include <android/log.h>
#include <sys/system_properties.h>
#include <unistd.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#include <fcntl.h>
#include <grp.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <string.h>
#include "remote.h"
#include "boundary.h"
#define TAG "FlameChreNative"
#define HIDDEN __attribute__((visibility("hidden")))
HIDDEN int flm_rpc_open(const char*,remote_handle*);
HIDDEN int flm_rpc_invoke(remote_handle,uint32_t,remote_arg*);
HIDDEN int flm_rpc_close(remote_handle);
_Static_assert(sizeof(remote_handle)==4,"legacy handle ABI");
_Static_assert(sizeof(remote_arg)==16,"remote arg ABI");
static _Atomic unsigned phase=C_OFF;
static _Atomic uint32_t live=C_INVALID;
static pthread_mutex_t opening=PTHREAD_MUTEX_INITIALIZER, synchronous=PTHREAD_MUTEX_INITIALIZER;
/* Stock init: user context_hub; group wakelock context_hub.
 * Primary gid is 3010. The 1080 supplementary gid is required for DAC. */
static bool uid_ok(void){
    gid_t g[8];bool hub=false;
    if(getuid()!=1080||geteuid()!=1080||getgid()!=3010||getegid()!=3010)return false;
    int n=getgroups(sizeof(g)/sizeof(*g),g);
    if(n<1)return false;
    for(int i=0;i<n;i++){if(g[i]==1080)hub=true;else if(g[i]!=3010)return false;}
    return hub;
}
static bool prop(const char*k,const char*v){char b[PROP_VALUE_MAX]={0};return __system_property_get(k,b)>0&&!strcmp(b,v);}
static bool ready(void){return uid_ok()&&prop("ro.product.vendor.device","flame")&&
    prop("ro.boot.flame_sensor_registry","1")&&prop("vendor.flame.sensor.registry_ready","1")&&
    prop("vendor.flame.sensor.ssc_ready","1")&&prop("vendor.flame.sensor.listener_registered","1")&&
    prop("vendor.flame.sensor.finish_stop_service","vendor.flame-ssc-wait")&&
    prop("vendor.flame.sensor.suid_observed","ready:r=ok,a=ok,g=ok")&&
    prop("init.svc.vendor.sensors","running");}
static const char nodepath[]="/dev/fastrpc-sdsp";
static const char nodelabel[]="u:object_r:vendor_flame_sdsp_rpc_device:s0";
static bool node_metadata(const struct stat *s){
    return S_ISCHR(s->st_mode)&&(s->st_mode&07777)==0440&&s->st_uid==1000&&s->st_gid==1080;
}
static bool node_equal(const struct stat*a,const struct stat*b){
    return node_metadata(a)&&node_metadata(b)&&a->st_dev==b->st_dev&&a->st_ino==b->st_ino&&a->st_rdev==b->st_rdev;
}
static bool label_matches(const char*label,ssize_t n){
    size_t k=sizeof(nodelabel)-1;
    return (n==(ssize_t)k || (n==(ssize_t)k+1&&label[k]==0))&&!memcmp(label,nodelabel,k);
}
HIDDEN bool flame_chre_device_ok(void){
    struct stat a,b;char label[96];
    unsigned p=atomic_load_explicit(&phase,memory_order_acquire);
    return ready()&&p>=C_SELECTED&&p<C_STOPPED&&!lstat(nodepath,&a)&&node_metadata(&a)&&
        label_matches(label,lgetxattr(nodepath,"security.selinux",label,sizeof label))&&
        !lstat(nodepath,&b)&&node_equal(&a,&b);
}
HIDDEN int flame_chre_open_device(void){
    /* Never probe or fall back to the secure node. O_RDONLY is implicit in
     * the stock SDK; pin and verify the actual opened descriptor, not a name. */
    struct stat before,actual,after;char label[96];
    if(!flame_chre_device_ok()||lstat(nodepath,&before)){errno=EACCES;return -1;}
    int fd=open(nodepath,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return -1;
    if(fstat(fd,&actual)||!node_equal(&before,&actual)||
       !label_matches(label,fgetxattr(fd,"security.selinux",label,sizeof label))||
       lstat(nodepath,&after)||!node_equal(&actual,&after)){
        int e=EACCES;close(fd);errno=e;return -1;
    }
    return fd;
}
static int denied(const char *s){errno=EACCES;__android_log_print(ANDROID_LOG_ERROR,TAG,"%s refused",s);return -EACCES;}
static bool timer_start(void){
    sigset_t s;struct sigaction a={.sa_handler=SIG_DFL};
    sigemptyset(&a.sa_mask);sigemptyset(&s);sigaddset(&s,SIGALRM);
    if(sigaction(SIGALRM,&a,NULL)||sigprocmask(SIG_UNBLOCK,&s,NULL))return false;
    alarm(12);return true;
}
int remote_handle_open(const char *name,remote_handle *out){
    if(!out)return denied("no output handle");
    *out=C_INVALID;
    if(!name||!uid_ok())return denied("caller");
    if(pthread_mutex_lock(&opening))return denied("open lock");
    int rc;
    if(!strcmp(name,C_STATIC)){
        if(atomic_load(&phase)!=C_OFF||!ready()||!timer_start()){rc=denied("ordered SSC prerequisite");goto done;}
        /* The SDK must see selected state during actual device open. Selection
         * itself does not establish attach and is never declared readiness. */
        atomic_store(&phase,C_SELECTED);
        if(!flame_chre_device_ok()){atomic_store(&phase,C_STOPPED);rc=denied("native SDSP node");goto done;}
        *out=0;rc=flm_rpc_open(name,out);
        if(rc||*out!=258u){atomic_store(&phase,C_STOPPED);if(!rc)rc=-EIO;*out=C_INVALID;}
        __android_log_print(rc?ANDROID_LOG_ERROR:ANDROID_LOG_INFO,TAG,"static selection rc=%d (not attach)",rc);
    }else if(!strcmp(name,C_MODULE)&&ready()&&atomic_load(&phase)>=C_SELECTED&&atomic_load(&phase)<C_STOPPED){
        uint32_t cached=atomic_load(&live);
        /* The generated stock stub calls open once before spawning its threads.
         * Do not fabricate a cached handle or create a duplicate session. */
        if(cached!=C_INVALID){rc=denied("duplicate module open");goto done;}
        *out=0;rc=flm_rpc_open(name,out);
        if(!rc&&*out!=C_INVALID&&*out!=0&&*out!=258u)atomic_store(&live,*out);
        else{if(!rc)rc=-EIO;*out=C_INVALID;}
        __android_log_print(rc?ANDROID_LOG_ERROR:ANDROID_LOG_INFO,TAG,"actual chre_slpi open rc=%d",rc);
    }else rc=denied("unexpected module");
done:
    pthread_mutex_unlock(&opening);
    return rc;
}
static bool layout(uint32_t s,remote_arg *a){
    if(s!=C_TIME_SYNC&&s!=C_RX)return a==NULL;
    if(!a||!a[0].buf.pv||a[0].buf.nLen!=4)return false;
    uint32_t requested;memcpy(&requested,a[0].buf.pv,4);
    if(s==C_TIME_SYNC)return requested==a[1].buf.nLen&&requested<=1048576u&&(!requested||a[1].buf.pv);
    return a[1].buf.pv&&a[1].buf.nLen==4&&requested==a[2].buf.nLen&&requested>0&&requested<=4096&&a[2].buf.pv;
}
int remote_handle_invoke(remote_handle h,uint32_t s,remote_arg *args){
    unsigned p=atomic_load_explicit(&phase,memory_order_acquire);
    if(!uid_ok()||h==C_INVALID||h!=atomic_load(&live)||!c_scalar(p,s)||!layout(s,args)||(p<C_RUNNING&&!ready()))return denied("CHRE RPC scalar/handle");
    bool runtime_sync=p==C_RUNNING&&(s==C_TIME_SYNC||s==C_STOP);
    if(runtime_sync){
        if(pthread_mutex_lock(&synchronous))return denied("sync lock");
        p=atomic_load(&phase);
        if(h!=atomic_load(&live)||p!=C_RUNNING){pthread_mutex_unlock(&synchronous);return denied("stopped runtime");}
        /* The stock daemon preloads nanoapps and sends HubInfo using method 5
         * after method 0. Bound each such synchronous call too. WAIT and RX
         * intentionally remain interruptible native waits; do not kill idle CHRE. */
        alarm(6);
    }
    int rc=flm_rpc_invoke(h,s,args);
    if(runtime_sync){
        if(!rc&&s==C_STOP)atomic_store(&phase,C_STOPPED);
        alarm(0);pthread_mutex_unlock(&synchronous);
    }
    if(rc){
        __android_log_print(ANDROID_LOG_ERROR,TAG,"actual CHRE method=%u rc=%d",s>>24,rc);
        return rc;
    }
    if(s==C_TIME_SYNC&&p==C_SELECTED)atomic_store(&phase,C_SYNCED);
    if(s==C_MONITOR)atomic_store(&phase,C_MONITORED);
    if(s==C_START){
        atomic_store(&phase,C_RUNNING);alarm(0);
        __android_log_print(ANDROID_LOG_INFO,TAG,"actual time sync + reverse monitor + start RPC returned success; HubInfo/nanoapps unverified");
    }
    if(s==C_STOP&&!runtime_sync)atomic_store(&phase,C_STOPPED);
    return rc;
}
int remote_handle_close(remote_handle h){
    if(!uid_ok()||h==C_INVALID||h!=atomic_load(&live))return denied("close unknown handle");
    if(pthread_mutex_lock(&synchronous))return denied("close sync lock");
    if(h!=atomic_load(&live)){pthread_mutex_unlock(&synchronous);return denied("close stale handle");}
    unsigned p=atomic_load(&phase);
    bool bounded=p>=C_RUNNING;
    if(bounded)alarm(6);
    int rc=flm_rpc_close(h);
    if(!rc){atomic_store(&live,C_INVALID);atomic_store(&phase,C_STOPPED);}
    if(bounded)alarm(0);
    pthread_mutex_unlock(&synchronous);
    return rc;
}
