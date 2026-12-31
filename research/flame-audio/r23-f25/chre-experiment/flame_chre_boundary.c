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
static pthread_mutex_t opening=PTHREAD_MUTEX_INITIALIZER;
static bool uid_ok(void){return getuid()==1080&&geteuid()==1080&&getgid()==1080&&getegid()==1080;}
static bool prop(const char*k,const char*v){char b[PROP_VALUE_MAX]={0};return __system_property_get(k,b)>0&&!strcmp(b,v);}
static bool ready(void){return uid_ok()&&prop("ro.product.vendor.device","flame")&&
    prop("ro.boot.flame_sensor_registry","1")&&prop("vendor.flame.sensor.registry_ready","1")&&
    prop("vendor.flame.sensor.ssc_ready","1")&&prop("vendor.flame.sensor.listener_registered","1");}
HIDDEN bool flame_chre_device_ok(void){
    struct stat st;
    return uid_ok()&&atomic_load_explicit(&phase,memory_order_acquire)>=C_SELECTED&&atomic_load(&phase)<C_STOPPED&&
        !lstat("/dev/fastrpc-sdsp",&st)&&S_ISCHR(st.st_mode)&&
        (st.st_mode&07777)==0440&&st.st_uid==1000&&st.st_gid==1080;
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
    }else if(!strcmp(name,C_MODULE)&&atomic_load(&phase)>=C_SELECTED&&atomic_load(&phase)<C_STOPPED){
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
    if(!uid_ok()||h==C_INVALID||h!=atomic_load(&live)||!c_scalar(p,s)||!layout(s,args))return denied("CHRE RPC scalar/handle");
    int rc=flm_rpc_invoke(h,s,args);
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
    if(s==C_STOP)atomic_store(&phase,C_STOPPED);
    return rc;
}
int remote_handle_close(remote_handle h){
    if(!uid_ok()||h==C_INVALID||h!=atomic_load(&live))return denied("close unknown handle");
    int rc=flm_rpc_close(h);
    if(!rc){atomic_store(&live,C_INVALID);atomic_store(&phase,C_STOPPED);}
    return rc;
}
