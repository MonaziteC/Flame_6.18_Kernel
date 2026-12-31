// SPDX-License-Identifier: BSD-3-Clause
// Engineering-only SDSP static listener for the paired boot experiment.
#include <android/log.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/eventfd.h>
#include <sys/system_properties.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include "remote.h"
#include "fastrpc_common.h"
#include "adsp_default_listener.h"
#include "flame_sensor_paths.h"
#define ITRANSPORT_PREFIX "'\":;./\\"
#define TAG "FlameSensorListener"
#define REGISTER_PROP "vendor.flame.sensor.listener_registered"
_Static_assert(DEFAULT_DOMAIN_ID == SDSP_DOMAIN_ID && SDSP_DOMAIN_ID == 2, "SDSP-only build");
_Static_assert(sizeof(remote_handle)==4, "legacy listener handle");
static bool published;
static bool value(const char *p,const char *expected) {
    char b[PROP_VALUE_MAX]={0};int n=__system_property_get(p,b);
    return n==(int)strlen(expected)&&!strcmp(b,expected);
}
static bool authorized(void) {
    return getuid()==1000&&geteuid()==1000&&getgid()==1000&&getegid()==1000&&
        value("ro.product.vendor.device","flame")&&value("ro.boot.flame_sensor_registry","1")&&
        value("vendor.flame.sensor.registry_ready","1")&& /* verified F15 SLPI + real QRTR advert via gate below */
        value("vendor.flame.sensor.ssc_ready","1")&&value("vendor.flame.sensor.first_hal_released","0")&&!value("sys.boot_completed","1");
}
static int failure(const char *stage,int code) {
    int saved=errno;
    if(published)(void)__system_property_set(REGISTER_PROP,"0");
    __android_log_print(ANDROID_LOG_ERROR,TAG,"%s failed rc=%d errno=%d",stage,code,saved);
    return 1;
}
static bool actual_eventfd(int fd) {
    if(fcntl(fd,F_GETFD)<0)return false;
    char path[64],target[64];
    snprintf(path,sizeof path,"/proc/self/fd/%d",fd);
    ssize_t n=readlink(path,target,sizeof target-1);
    if(n<=0||(size_t)n>=sizeof target-1)return false;
    target[n]=0;return !strcmp(target,"anon_inode:[eventfd]");
}
int main(int argc,char **argv) {
    /* Init start can still execute after its earlier helper failed. Refuse
     * before any SDK operation, and never try after ordinary boot complete. */
    if(argc!=2||strcmp(argv[1],"sensorspd")||!authorized()||value(REGISTER_PROP,"1"))
        return failure("early readiness prerequisite",EINVAL);
    struct sigaction sa={.sa_handler=SIG_DFL};sigset_t alrm;
    sigemptyset(&sa.sa_mask);sigemptyset(&alrm);sigaddset(&alrm,SIGALRM);
    if(sigaction(SIGALRM,&sa,NULL)||sigprocmask(SIG_UNBLOCK,&alrm,NULL))
        return failure("bounded startup setup",errno);
    alarm(30);
    if(flame_registry_ready()||!authorized())return failure("RAM registry prerequisite",errno);
    remote_handle pd=UINT32_MAX;
    int rc=remote_handle_open(ITRANSPORT_PREFIX "createstaticpd:sensorspd",&pd);
    if(rc)return failure("select sensorspd",rc);
    // Real first operation/legacy method0 executes native attach + register.
    rc=adsp_default_listener_register();
    if(rc)return failure("DSP default listener register",rc);
    remote_handle eventfd=UINT32_MAX;
    rc=remote_handle_open(ITRANSPORT_PREFIX "geteventfd",&eventfd);
    if(rc||eventfd>INT_MAX||!actual_eventfd((int)eventfd))
        return failure("real reverse eventfd",rc?rc:EINVAL);
    if(!authorized())return failure("early authorization changed",EPERM);
    /* Actual registration and eventfd, not a physical sensor result. The
     * independent waiter runs real SUID queries before allowing first HAL.
     * It does not wait for a callback that the HAL itself might trigger. */
    if(__system_property_set(REGISTER_PROP,"1"))return failure("registered property",errno);
    published=true;
    alarm(0);
    __android_log_print(ANDROID_LOG_INFO,TAG,"actual sensor PD listener registration + valid eventfd; reverse callback not yet proven");
    struct timespec begin,now;
    if(clock_gettime(CLOCK_MONOTONIC,&begin))return failure("clock",errno);
    bool proved=false,observed_timeout=false;
    struct pollfd p={.fd=(int)eventfd,.events=POLLIN};
    for(;;){
        int n=poll(&p,1,proved?-1:(observed_timeout?2000:250));
        if(!proved&&flame_reverse_count()){
            proved=true;
            __android_log_print(ANDROID_LOG_INFO,TAG,"observed successful native DSP reverse invocation (not sensor sample)");
        }
        if(n==0){
            if(clock_gettime(CLOCK_MONOTONIC,&now))return failure("clock",errno);
            if(!proved&&!observed_timeout&&now.tv_sec-begin.tv_sec>=180){
                observed_timeout=true;
                __android_log_print(ANDROID_LOG_WARN,TAG,"no successful callback observed during first 180s; keep valid registered listener waiting");
            }
            continue;
        }
        if(n<0&&errno==EINTR)continue;
        if(n<0||p.revents!=POLLIN)return failure("reverse listener poll",n);
        eventfd_t v=0;
        if(eventfd_read((int)eventfd,&v))return failure("reverse listener eventfd read",errno);
        if(v)return failure("SDSP listener exit event (no blind restart)",EIO);
    }
}

