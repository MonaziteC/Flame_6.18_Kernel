// SPDX-License-Identifier: GPL-2.0-only
#include <sys/mount.h>
#include <sys/reboot.h>
#include <stdio.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include "ion-guest.h"
int flame_kms_vm(void);
int main(void) {
    if (getpid()!=1 || mount("devtmpfs","/dev","devtmpfs",0,NULL)) return 1;
    int console=open("/dev/console",O_RDWR);
    if (console<0 || dup2(console,1)<0 || dup2(console,2)<0) return 2;
    int log=open("/dev/kmsg",O_WRONLY);
    if (mount("sysfs","/sys","sysfs",MS_RDONLY,NULL)==0 &&
        access("/sys/bus/platform/drivers/qseecom",F_OK)==0 &&
        access("/dev/qseecom",F_OK)<0 && errno==ENOENT &&
        access("/sys/firmware/devicetree/base/flame-virt-test",F_OK)==0) {
        dprintf(log,"<4>FLAME SCM BUILTIN DRIVER REGISTERED UNBOUND\n");
        if (!test_ion(log)) return flame_kms_vm();
    } else dprintf(log,"<3>FLAME VM registration check failed errno=%d\n",errno);
    reboot(RB_POWER_OFF);
    return 1;
}
