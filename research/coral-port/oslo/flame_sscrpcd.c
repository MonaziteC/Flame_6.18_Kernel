// SPDX-License-Identifier: BSD-3-Clause
// Engineering-only SDSP static listener. No fallback transport, ADSP or
// root PD attachment. The public Qualcomm 32-bit default-listener stub is
// used for the registration actually sent to the DSP.
#include <android/log.h>
#include <errno.h>
#include <limits.h>
#include <poll.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <sys/eventfd.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include "remote.h"
#include "fastrpc_common.h"
#include "adsp_default_listener.h"
#include "flame_sensor_paths.h"
#define ITRANSPORT_PREFIX "'\":;./\\"
#define TAG "FlameSensorListener"
_Static_assert(DEFAULT_DOMAIN_ID == SDSP_DOMAIN_ID && SDSP_DOMAIN_ID == 2, "SDSP-only build");
_Static_assert(sizeof(remote_handle)==4, "legacy listener handle");
static int failure(const char *stage,int code) {
    __android_log_print(ANDROID_LOG_ERROR,TAG,"%s failed rc=%d errno=%d",stage,code,errno);
    return 1;
}
int main(int argc, char **argv) {
    if(argc!=2 || strcmp(argv[1],"sensorspd")) return failure("usage",EINVAL);
    // Bound any blocked setup, including an unresponsive real device ioctl.
    struct sigaction sa={.sa_handler=SIG_DFL};
    sigset_t alrm;
    sigemptyset(&sa.sa_mask);
    sigemptyset(&alrm);
    sigaddset(&alrm,SIGALRM);
    if(sigaction(SIGALRM,&sa,NULL) || sigprocmask(SIG_UNBLOCK,&alrm,NULL))
        return failure("bounded startup setup",errno);
    alarm(30);
    if(flame_registry_ready()) return failure("RAM registry prerequisite",errno);
    remote_handle pd=UINT32_MAX;
    // This only selects SENSORS_STATICPD. Do not log it as a successful attach.
    int rc=remote_handle_open(ITRANSPORT_PREFIX "createstaticpd:sensorspd",&pd);
    if(rc) return failure("select sensorspd",rc);
    // Real first operation/legacy method 0, not fabricated success.
    rc=adsp_default_listener_register();
    if(rc) return failure("DSP default listener register",rc);
    remote_handle eventfd=UINT32_MAX;
    rc=remote_handle_open(ITRANSPORT_PREFIX "geteventfd",&eventfd);
    if(rc || eventfd>INT_MAX) return failure("reverse eventfd",rc?rc:EINVAL);
    alarm(0);
    __android_log_print(ANDROID_LOG_INFO,TAG,"sensor PD default listener registered, reverse eventfd available; callback not yet proven");
    struct timespec begin, now;
    if(clock_gettime(CLOCK_MONOTONIC,&begin)) return failure("clock",errno);
    bool proved=false;
    struct pollfd p={.fd=(int)eventfd,.events=POLLIN};
    for(;;) {
        int n=poll(&p,1,proved?-1:250);
        if(!proved && flame_reverse_count()) {
            proved=true;
            __android_log_print(ANDROID_LOG_INFO,TAG,"observed successful native DSP reverse invocation");
        }
        if(n==0) {
            if(clock_gettime(CLOCK_MONOTONIC,&now)) return failure("clock",errno);
            if(now.tv_sec-begin.tv_sec>=30 && !proved) return failure("no successful DSP callback within 30s",ETIMEDOUT);
            continue;
        }
        if(n<0 && errno==EINTR) continue;
        if(n<0 || p.revents!=POLLIN) return failure("reverse listener poll",n);
        eventfd_t v=0;
        if(eventfd_read((int)eventfd,&v)) return failure("reverse listener eventfd read",errno);
        if(v) return failure("SDSP listener exit event (no blind restart)",EIO);
    }
}
