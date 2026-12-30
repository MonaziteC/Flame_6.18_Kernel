/* SPDX-License-Identifier: Apache-2.0 */
/* Exact companion kernel/vendor manual-start contract, no broad sysfs scans. */
#ifndef FLAME_SLPI_CONTRACT_H
#define FLAME_SLPI_CONTRACT_H
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <linux/openat2.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <unistd.h>
#ifdef __ANDROID__
#include <sys/system_properties.h>
#endif
/* ACK Flame platform.c pins the root SoC bus device name to "soc".
 * DT node soc@0 is NOT the kernel device path. Never try alternates. */
#define SLPI_BASE "devices/platform/soc/5c00000.remoteproc/"
#define SLPI_RPROC SLPI_BASE "remoteproc/remoteproc0/"
#define SLPI_MANUAL SLPI_BASE "flame_slpi_manual_boot"
#define SLPI_NAME SLPI_RPROC "name"
#define SLPI_STATE SLPI_RPROC "state"
#define SEED_PROP "vendor.flame.sensor.registry_ready"
#define BOOT_OK_PROP "vendor.flame.sensor.slpi_boot_ok"
#define ATTEMPT_PROP "vendor.flame.sensor.slpi_attempted"
#define SAFE_SKIP_PROP "vendor.flame.sensor.slpi_safe_skip"
#define HAL_RELEASE_PROP "vendor.flame.sensor.first_hal_released"
#define SSC_READY_PROP "vendor.flame.sensor.ssc_ready"
#define LISTENER_PROP "vendor.flame.sensor.listener_registered"
static inline int beneath(int root,const char *p,unsigned long flags){
 struct open_how h={.flags=flags|O_CLOEXEC|O_NOFOLLOW,.resolve=RESOLVE_BENEATH|RESOLVE_NO_SYMLINKS|RESOLVE_NO_XDEV};
 return (int)syscall(SYS_openat2,root,p,&h,sizeof h);
}
static inline int sys_root(void){
 int fd=open("/sys",O_PATH|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);struct statfs s;
 if(fd<0)return -1;
 if(fstatfs(fd,&s)||s.f_type!=SYSFS_MAGIC){int e=errno?errno:EPROTO;close(fd);errno=e;return -1;}return fd;
}
static inline int sys_leaf(int root,const char*p,char*out,size_t cap,struct stat *meta){
 int fd=beneath(root,p,O_RDONLY);if(fd<0)return -1;
 struct stat st;struct statfs fs;int rc=-1;
 if(fstat(fd,&st)||fstatfs(fd,&fs))goto done;
 if(!S_ISREG(st.st_mode)||fs.f_type!=SYSFS_MAGIC){errno=EPROTO;goto done;}
 ssize_t n;do n=read(fd,out,cap-1);while(n<0&&errno==EINTR);
 if(n<2||(size_t)n>=cap-1||out[n-1]!='\n'){if(n>=0)errno=EPROTO;goto done;}
 --n;if(memchr(out,0,(size_t)n)||memchr(out,'\n',(size_t)n)){errno=EPROTO;goto done;}
 out[n]=0;if(meta)*meta=st;rc=0;
done:;
 int e=errno;close(fd);errno=e;return rc;
}
static inline bool identity(int root){
 char b[32];
 if(sys_leaf(root,SLPI_MANUAL,b,sizeof b,NULL))return false;
 if(strcmp(b,"1")){errno=EPROTO;return false;}
 if(sys_leaf(root,SLPI_NAME,b,sizeof b,NULL))return false;
 if(strcmp(b,"slpi")){errno=EPROTO;return false;}
 return true;
}
#ifdef __ANDROID__
static inline bool prop_is(const char *p,const char*v){
 char b[PROP_VALUE_MAX]={0};int n=__system_property_get(p,b);
 return n==(int)strlen(v)&&!strcmp(b,v);
}
static inline bool paired(void){
 return prop_is("ro.boot.flame_sensor_registry","1")&&prop_is("ro.product.vendor.device","flame");
}
static inline bool pre_boot_seed(void){
 return paired()&&prop_is(SEED_PROP,"1")&&prop_is(HAL_RELEASE_PROP,"0")&&!prop_is("sys.boot_completed","1");
}
#endif
#endif

