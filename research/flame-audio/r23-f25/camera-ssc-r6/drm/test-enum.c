/* Host-only model of directory/index/devnode metadata. Links the real patched
 * drmGetDevices2 and drmGetDevice2. Real device labels and EGL context remain
 * hardware gates: no fake success path exists in the installed ELF. */
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#include "xf86drm.h"

static int no_dev,no_class,deny_node,primary_opens,class_opens,notnode_stats;
static const char *dir0,*dir1;
extern DIR *__real_opendir(const char*);
DIR *__wrap_opendir(const char *path) {
    if (!strcmp(path,"/dev/dri")) { ++primary_opens; if(!no_dev) return __real_opendir(dir0); errno=no_dev; return NULL; }
    if (!strcmp(path,"/sys/class/drm")) { ++class_opens; if(!no_class) return __real_opendir(dir1); errno=no_class; return NULL; }
    assert(!"unexpected directory");return NULL;
}
int __wrap_stat(const char *path,struct stat *st) {
    memset(st,0,sizeof(*st));
    const char *prefix="/dev/dri/";
    if (!strncmp(path,prefix,strlen(prefix))) {
        const char *n=path+strlen(prefix); int minor=-1;
        if (!strcmp(n,"card1")) minor=1;
        else if (!strcmp(n,"renderD128")) minor=128;
        else if (!strcmp(n,"renderD129")) { /* forged regular file: must fail */
            st->st_mode=S_IFREG|0444; return 0;
        } else if (!strcmp(n,"renderD130")) { /* unrelated character device */
            st->st_mode=S_IFCHR|0660; st->st_rdev=makedev(5,2); return 0;
        } else if (!strcmp(n,"card2")) {errno=ENOENT;return -1;}
        else {++notnode_stats;errno=ENOENT;return -1;}
        if(deny_node) {errno=EACCES;return -1;}
        st->st_mode=S_IFCHR|0660; st->st_rdev=makedev(226,minor); return 0;
    }
    if (!strcmp(path,"/sys/dev/char/226:1/device/drm")||!strcmp(path,"/sys/dev/char/226:128/device/drm")) {
        st->st_mode=S_IFDIR|0555; return 0;
    }
    errno=ENOENT;return -1;
}
int __wrap_fstat(int fd,struct stat *st){
    if(fd!=10000){errno=EBADF;return -1;}
    return __wrap_stat("/dev/dri/renderD128",st);
}
ssize_t __wrap_readlink(const char *path,char *buf,size_t len){
    if(!strcmp(path,"/sys/dev/char/226:1/device/subsystem")||!strcmp(path,"/sys/dev/char/226:128/device/subsystem")){
        const char *v="../../../../bus/platform";size_t n=strlen(v); assert(n<len); memcpy(buf,v,n);return n;
    }
    errno=ENOENT;return -1;
}
FILE *__wrap_fopen(const char *path,const char *mode){
    if (!strcmp(path,"/sys/dev/char/226:1/device/uevent")||!strcmp(path,"/sys/dev/char/226:128/device/uevent")){
        static char metadata[]="OF_FULLNAME=/test/path\nOF_COMPATIBLE_N=1\nOF_COMPATIBLE_0=unit-test,platform\n";
        return fmemopen(metadata,sizeof(metadata)-1,"r");
    }
    errno=ENOENT;return NULL;
}
static void check_real_abi(void){
    drmDevicePtr ds[4]={},d=NULL;
    assert(drmGetDevices2(0,NULL,0)==1);
    assert(drmGetDevices2(0,ds,4)==1 && ds[0]!=NULL);
    assert(ds[0]->available_nodes==((1<<DRM_NODE_PRIMARY)|(1<<DRM_NODE_RENDER)));
    assert(!strcmp(ds[0]->nodes[DRM_NODE_PRIMARY],"/dev/dri/card1"));
    assert(!strcmp(ds[0]->nodes[DRM_NODE_RENDER],"/dev/dri/renderD128"));
    assert(!strcmp(ds[0]->businfo.platform->fullname,"/test/path"));
    assert(!strcmp(ds[0]->deviceinfo.platform->compatible[0],"unit-test,platform"));
    assert(drmGetDevice2(10000,0,&d)==0 && d && drmDevicesEqual(ds[0],d));drmFreeDevice(&d);
    drmFreeDevices(ds,1);
}
int main(int argc,char **argv){
    assert(argc==3);dir0=argv[1];dir1=argv[2];
#ifdef EXPECT_UNPATCHED_FAILURE
    assert(drmGetDevices2(0,NULL,0)==1);
    no_dev=EACCES;assert(drmGetDevices2(0,NULL,0)==-EACCES && !class_opens);
    puts("PASS unmodified pinned source reproduces EACCES instead of a DRM device");
    return 0;
#endif
    check_real_abi();assert(primary_opens>0 && !class_opens);puts("PASS default remains first and only successful index");
    no_dev=EACCES; check_real_abi();assert(class_opens==3 && notnode_stats==0);
    puts("PASS protected /dev/dri, real drmGetDevices2/count/list + drmGetDevice2(fd) + upstream node merge/bus and uevent");
    no_dev=EPERM;check_real_abi(); assert(class_opens==6 && notnode_stats==0);
    puts("PASS also handles EPERM; filters connector/class-only entries; ignores regular, missing and non-DRM chars");
    deny_node=1;assert(drmGetDevices2(0,NULL,0)==0);deny_node=0;
    puts("PASS sysfs names grant no actual devnode access");
    no_class=EACCES;assert(drmGetDevices2(0,NULL,0)==-EACCES);no_class=0;
    puts("PASS both indexes denied -> explicit failure");
    int saved=class_opens;no_dev=EMFILE;assert(drmGetDevices2(0,NULL,0)==-EMFILE&&class_opens==saved);
    no_dev=ENOENT;assert(drmGetDevices2(0,NULL,0)==-ENOENT&&class_opens==saved);
    assert(drmGetDevice2(-1,0,NULL)==-EINVAL);
    assert(drmGetDevices2(2,NULL,0)==-EINVAL && class_opens==saved);
    puts("PASS unrelated errors/invalid args are preserved");
    return 0;
}
