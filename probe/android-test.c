// SPDX-License-Identifier: GPL-2.0-only
#include <sys/system_properties.h>
#include <sys/ioctl.h>
#include <stdint.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#ifndef __BIONIC__
#error Requires Android NDK Bionic
#endif
int main(void){
    int fd=open("/binderfs/diagnostic",O_RDWR|O_CLOEXEC);
    int32_t version=0;
    if(fd>=0){ if(ioctl(fd,_IOWR('b',9,int32_t),&version)) version=0; close(fd); }
    char buf[PROP_VALUE_MAX]={0};
    int prop=__system_property_get("ro.build.version.sdk",buf);
    FILE *f=fopen("/bionic.next","w");
    if(!f) return 1;
    fprintf(f,"bionic=ok ndk_api=%d binder_ndk=%d android_props=%s\n",
            __ANDROID_API__,version,prop>0?"present":"absent");
    fclose(f);
    return rename("/bionic.next","/bionic.result")!=0;
}
