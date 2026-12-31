// SPDX-License-Identifier: BSD-3-Clause
// Sensor DSP request paths are translated only in this private library.
// Never grant file write access by mapping to the physical persist partition.
#define _GNU_SOURCE
#include "flame_sensor_paths.h"
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/magic.h>
#include <linux/openat2.h>
#include <stdbool.h>
#include <stdatomic.h>
#include <pthread.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/vfs.h>
#include <unistd.h>

#ifndef FLAME_RAM_ROOT
#define FLAME_RAM_ROOT "/mnt/vendor/persist/sensors/registry"
#endif
#ifndef FLAME_RAM_ANCHOR
#define FLAME_RAM_ANCHOR "/mnt"
#endif
#ifndef FLAME_RAM_RELATIVE
#define FLAME_RAM_RELATIVE "vendor/persist/sensors/registry"
#endif
#ifndef FLAME_CONFIG_ROOT
#define FLAME_CONFIG_ROOT "/vendor/etc/sensors/config"
#endif
#ifndef FLAME_DSP_ROOT
#define FLAME_DSP_ROOT "/vendor/dsp"
#endif
#ifndef FLAME_RFSA_ROOT
#define FLAME_RFSA_ROOT "/vendor/lib/rfsa/adsp"
#endif
#define SOCROOT "/sys/devices/soc0"

struct route { const char *root; const char *rel; bool ram; };

static _Atomic uint32_t callbacks;
void flame_reverse_note(void) { atomic_fetch_add_explicit(&callbacks,1,memory_order_relaxed); }
uint32_t flame_reverse_count(void) { return atomic_load_explicit(&callbacks,memory_order_relaxed); }

static int reject(int why) { errno = why; return -1; }

static const char *relative(const char *p, const char *prefix) {
    size_t n = strlen(prefix);
    if (strncmp(p, prefix, n)) return NULL;
    if (!p[n]) return ".";
    return p[n] == '/' ? p + n + 1 : NULL;
}

static bool valid_rel(const char *p) {
    // "." only represents the root for read/stat/opendir.
    if (!strcmp(p, ".")) return true;
    if (!*p || *p == '/' || strlen(p) >= PATH_MAX) return false;
    const char *q = p;
    while (*q) {
        const char *e = strchr(q, '/');
        size_t n = e ? (size_t)(e-q) : strlen(q);
        if (!n || (n==1 && q[0]=='.') || (n==2 && q[0]=='.' && q[1]=='.'))
            return false;
        if (!e) return true;
        q=e+1;
        if (!*q) return false;
    }
    return false;
}

static int route(const char *path, bool modify, struct route *r) {
    if (!path || !*path) return reject(EINVAL);
    if (!strcmp(path,"/persist/sensors/registry/registry/../sns_reg_version")) path="/persist/sensors/registry/sns_reg_version";
    if (!strcmp(path,"/mnt/vendor/persist/sensors/registry/registry/../sns_reg_version")) path="/mnt/vendor/persist/sensors/registry/sns_reg_version";
    const char *p;
    // Match config before registry; config always comes from vendor, not a
    // copied XL tree or stale RAM material.
    if ((p=relative(path,"/persist/sensors/registry/config")) ||
        (p=relative(path,"/mnt/vendor/persist/sensors/registry/config")) ||
        (p=relative(path,"/vendor/etc/sensors/config"))) {
        *r=(struct route){FLAME_CONFIG_ROOT,p,false};
    } else if ((p=relative(path,"/persist/sensors/registry")) ||
               (p=relative(path,"/mnt/vendor/persist/sensors/registry"))) {
        *r=(struct route){FLAME_RAM_ROOT,p,true};
    } else if ((p=relative(path,"/vendor/dsp"))) {
        *r=(struct route){FLAME_DSP_ROOT,p,false};
    } else if ((p=relative(path,"/vendor/lib/rfsa/adsp"))) {
        *r=(struct route){FLAME_RFSA_ROOT,p,false};
    } else if ((p=relative(path,SOCROOT)) &&
               (!strcmp(p,".") || !strcmp(p,"soc_id") || !strcmp(p,"revision") ||
                !strcmp(p,"hw_platform") || !strcmp(p,"platform_version") ||
                !strcmp(p,"platform_subtype") || !strcmp(p,"platform_subtype_id"))) {
        *r=(struct route){SOCROOT,p,false};
    } else return reject(EACCES);
    if (!valid_rel(r->rel)) return reject(EACCES);
    if (modify && (!r->ram || !strcmp(r->rel,".") || !strcmp(r->rel,"registry"))) return reject(EROFS);
    // A second spelling of the reserved config path must not enter RAM.
    if (r->ram && relative(r->rel,"config")) return reject(EROFS);
    return 0;
}

static int beneath(int root, const char *path, int flags, mode_t mode) {
    /* openat2 validates O_PATH combinations strictly; O_NONBLOCK is
         * meaningful only for a real open, not an O_PATH metadata handle. */
    struct open_how h = {.flags=(unsigned long)(flags|O_CLOEXEC|O_NOFOLLOW|
                                                  ((flags&O_PATH)?0:O_NONBLOCK)),
                         .mode=mode,
                         .resolve=RESOLVE_BENEATH|RESOLVE_NO_SYMLINKS|RESOLVE_NO_XDEV};
    return (int)syscall(SYS_openat2,root,path,&h,sizeof h);
}

/* Each process authenticates the seed once, then pins its directory inode.
 * Per-call marker validation was incorrect: the DSP may legitimately replace
 * sns_reg_version through remove/create or an atomic rename.  A live marker
 * is not an authority for switching to a different directory.
 */
static pthread_mutex_t registry_lock = PTHREAD_MUTEX_INITIALIZER;
static int registry_fd = -1;
static bool registry_poisoned;
static struct stat registry_identity;

static int open_named_registry(void) {
    int anchor=open(FLAME_RAM_ANCHOR,O_PATH|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    if(anchor<0) return -1;
    struct statfs fs;
    if(fstatfs(anchor,&fs)||fs.f_type!=TMPFS_MAGIC){
        close(anchor); return reject(EACCES);
    }
    int fd=beneath(anchor,FLAME_RAM_RELATIVE,O_RDONLY|O_DIRECTORY,0);
    int e=errno;
    close(anchor);
    if(fd<0) return reject(e);
    if(fstatfs(fd,&fs)||fs.f_type!=TMPFS_MAGIC){
        close(fd); return reject(EACCES);
    }
    return fd;
}

static bool valid_seed(int root) {
    int leaf=beneath(root,"registry",O_RDONLY|O_DIRECTORY,0);
    int ver=beneath(root,"sns_reg_version",O_RDONLY,0);
    struct stat st={0};
    bool good=leaf>=0 && ver>=0 && !fstat(ver,&st) &&
             S_ISREG(st.st_mode) && st.st_size>0 && st.st_size<=4096;
    if(ver>=0) close(ver);
    if(!good){if(leaf>=0)close(leaf);return false;}
    DIR *dir=fdopendir(leaf);
    if(!dir){close(leaf);return false;}
    unsigned count=0;
    size_t nonempty=0;
    for(;;){
        errno=0;
        struct dirent *de=readdir(dir);
        if(!de){if(errno)good=false;break;}
        if(!strcmp(de->d_name,".")||!strcmp(de->d_name,".."))continue;
        /* Seeded by the exact board's bounded flat registry copier. No
         * symlink or subdirectory must enter the object set. Metadata only;
         * no sensor calibration bytes are logged or interpreted. */
        int item=beneath(dirfd(dir),de->d_name,O_PATH,0);
        if(++count>2048||item<0||fstat(item,&st)||!S_ISREG(st.st_mode)||
           st.st_size<0||st.st_size>4*1024*1024){
            if(item>=0)close(item);
            good=false;break;
        }
        if(st.st_size>0)nonempty++;
        close(item);
    }
    closedir(dir);
    return good && count>0 && nonempty>0;
}

/* Hand back a new descriptor to the same authority, never the current
 * pathname's descriptor. If the pathname is moved/replaced, permanently
 * refuse further registry operations on this listener lifetime. */
static int registry_dup(void) {
    int lock=pthread_mutex_lock(&registry_lock);
    if(lock)return reject(lock);
    int ret=-1, e=EACCES;
    if(registry_poisoned)goto done;
    int current=open_named_registry();
    if(current<0){
        registry_poisoned=true; e=errno; goto done;
    }
    struct stat st;
    if(fstat(current,&st)){
        e=errno; close(current); registry_poisoned=true; goto done;
    }
    if(registry_fd<0){
        if(!valid_seed(current)){
            close(current); registry_poisoned=true; goto done;
        }
        registry_identity=st;
        registry_fd=current; /* lifetime pin; no mutable seed path lookup */
    } else {
        close(current);
        if(st.st_dev!=registry_identity.st_dev || st.st_ino!=registry_identity.st_ino){
            registry_poisoned=true; e=ESTALE; goto done;
        }
    }
    ret=fcntl(registry_fd,F_DUPFD_CLOEXEC,3);
    if(ret<0)e=errno;
done:
    pthread_mutex_unlock(&registry_lock);
    if(ret<0)errno=e;
    return ret;
}

static int open_root(const struct route *r) {
    if(r->ram)return registry_dup();
    // The known SOC directory may be a kernel-created symlink (soc0).
    // All other roots must themselves be regular, named directories.
    int fd=open(r->root,(strcmp(r->root,SOCROOT)?O_RDONLY:O_PATH)|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    if (fd<0) return -1;
    struct statfs fs;
    if (fstatfs(fd,&fs) ||
        (!strcmp(r->root,SOCROOT) && fs.f_type != SYSFS_MAGIC)) {
        close(fd);
        return reject(EACCES);
    }
    return fd;
}

int flame_registry_ready(void) {
    int root=registry_dup();
    if(root<0)return -1;
    close(root);
    return 0;
}

static int pathfd(const char *path, bool modify, int flags, mode_t mode) {
    struct route r;
    if (route(path,modify,&r)) return -1;
    int root=open_root(&r);
    if (root<0) return -1;
    int fd=beneath(root,r.rel,flags,mode);
    int e=errno;
    close(root);
    errno=e;
    return fd;
}

static FILE *r5_flame_fopen(const char *path, const char *mode) {
    if (!mode) { errno=EINVAL; return NULL; }
    int flags;
    if (!strcmp(mode,"r") || !strcmp(mode,"rb")) flags=O_RDONLY;
    else if (!strcmp(mode,"r+") || !strcmp(mode,"r+b") || !strcmp(mode,"rb+")) flags=O_RDWR;
    else if (!strcmp(mode,"w") || !strcmp(mode,"wb")) flags=O_WRONLY|O_CREAT|O_TRUNC;
    else if (!strcmp(mode,"w+") || !strcmp(mode,"w+b") || !strcmp(mode,"wb+")) flags=O_RDWR|O_CREAT|O_TRUNC;
    else if (!strcmp(mode,"a") || !strcmp(mode,"ab")) flags=O_WRONLY|O_CREAT|O_APPEND;
    else if (!strcmp(mode,"a+") || !strcmp(mode,"a+b") || !strcmp(mode,"ab+")) flags=O_RDWR|O_CREAT|O_APPEND;
    else { errno=EINVAL; return NULL; }
    int fd=pathfd(path,(flags&O_ACCMODE)!=O_RDONLY,flags,(flags&O_CREAT)?0660:0);
    if (fd<0) return NULL;
    struct stat st;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode)) { close(fd); errno=EACCES; return NULL; }
    FILE *f=fdopen(fd,mode);
    if (!f) { int e=errno; close(fd); errno=e; }
    return f;
}

static FILE *r5_flame_freopen(const char *path, const char *mode, FILE *stream) {
    // No verified sensor firmware request needs stream rebind. Do not
    // reopen a pathname outside the descriptor-based safety contract.
    (void)path; (void)mode; (void)stream;
    errno=ENOTSUP; return NULL;
}

static DIR *r5_flame_opendir(const char *path) {
    int fd=pathfd(path,false,O_RDONLY|O_DIRECTORY,0);
    if (fd<0) return NULL;
    DIR *d=fdopendir(fd);
    if (!d) { int e=errno; close(fd); errno=e; }
    return d;
}

static int r5_flame_stat(const char *path, struct stat *st) {
    int fd=pathfd(path,false,O_PATH,0);
    if (fd<0) return -1;
    int ret=fstat(fd,st), e=errno;
    if (!ret && S_ISLNK(st->st_mode)) { ret=-1; e=EACCES; }
    close(fd); errno=e; return ret;
}

static int parentfd(const char *path,char leaf[NAME_MAX+1]) {
    struct route r;
    char parent[PATH_MAX];
    if (route(path,true,&r)) return -1;
    const char *end=strrchr(r.rel,'/');
    const char *base=end?end+1:r.rel;
    if (strlen(base)>NAME_MAX || !*base) return reject(EINVAL);
    strcpy(leaf,base);
    if (!end) strcpy(parent,".");
    else { size_t n=(size_t)(end-r.rel); memcpy(parent,r.rel,n); parent[n]=0; }
    int root=open_root(&r);
    if (root<0) return -1;
    int fd=beneath(root,parent,O_RDONLY|O_DIRECTORY,0), e=errno;
    close(root); errno=e; return fd;
}

static int r5_flame_mkdir(const char *path, mode_t mode) {
    char name[NAME_MAX+1]; int fd=parentfd(path,name);
    if (fd<0) return -1;
    int r=mkdirat(fd,name,mode&0770), e=errno;
    close(fd); errno=e; return r;
}
static int r5_flame_remove(const char *path) {
    char name[NAME_MAX+1]; int fd=parentfd(path,name);
    if (fd<0) return -1;
    struct stat st;
    int r=fstatat(fd,name,&st,AT_SYMLINK_NOFOLLOW);
    if (!r && (!S_ISREG(st.st_mode) && !S_ISDIR(st.st_mode))) r=reject(EACCES);
    if (!r) r=unlinkat(fd,name,S_ISDIR(st.st_mode)?AT_REMOVEDIR:0);
    int e=errno; close(fd); errno=e; return r;
}
static int r5_flame_rmdir(const char *path) {
    char name[NAME_MAX+1]; int fd=parentfd(path,name);
    if (fd<0) return -1;
    int r=unlinkat(fd,name,AT_REMOVEDIR), e=errno;
    close(fd); errno=e; return r;
}
static int r5_flame_rename(const char *oldpath,const char *newpath) {
    char a[NAME_MAX+1],b[NAME_MAX+1];
    int old=parentfd(oldpath,a);
    if(old<0) return -1;
    int new=parentfd(newpath,b);
    if(new<0) { int e=errno; close(old); errno=e; return -1; }
    struct stat st;
    int r=fstatat(old,a,&st,AT_SYMLINK_NOFOLLOW);
    if (!r && !S_ISREG(st.st_mode)) r=reject(EACCES);
    if (!r) r=renameat(old,a,new,b);
    int e=errno; close(new); close(old); errno=e; return r;
}
// SPDX-License-Identifier: BSD-3-Clause
// Dynamic counters never grant access or substitute file contents.
static _Atomic uint32_t m19_ok,m19_bad;
void flame_abs19_note(int rc){atomic_fetch_add_explicit(rc?&m19_bad:&m19_ok,1,memory_order_relaxed);}
static _Atomic uint32_t fs_ok, fs_fail, fs_first, fs_last, dispatch_bad, dispatch_last;
static unsigned path_class(const char *s) {
    const char *p;
    if (!s) return 0;
    if (relative(s,"/vendor/etc/sensors/config") ||
        relative(s,"/mnt/vendor/persist/sensors/registry/config") ||
        relative(s,"/persist/sensors/registry/config")) return 1;
    p=relative(s,"/persist/sensors/registry");
    if (!p) p=relative(s,"/mnt/vendor/persist/sensors/registry");
    if(p) {
        if(!strcmp(p,"sns_reg_version")) return 2;
        if(!strcmp(p,"temp.json")) return 3;
        if(relative(p,"registry")) return 4;
        return 5;
    }
    if(relative(s,SOCROOT)) return 6;
    if(relative(s,FLAME_DSP_ROOT)||relative(s,FLAME_RFSA_ROOT))return 7;
    return 0;
}
static void io_note(int op,const char *p,bool ok,int e) {
    unsigned c=path_class(p);
    atomic_fetch_or_explicit(ok?&fs_ok:&fs_fail,1u<<c,memory_order_relaxed);
    if(!ok){
        uint32_t entry=(op<<24)|(c<<16)|((uint32_t)e&65535),zero=0;
        atomic_compare_exchange_strong_explicit(&fs_first,&zero,entry,memory_order_relaxed,memory_order_relaxed);
        atomic_store_explicit(&fs_last,entry,memory_order_relaxed);
    }
}
void flame_dispatch_observe(uint32_t sc,int result) {
    if(!result) { flame_reverse_note();return; }
    atomic_fetch_add_explicit(&dispatch_bad,1,memory_order_relaxed);
    /* Method number, not DSP handle/address, NUL string or registry data. */
    atomic_store_explicit(&dispatch_last,((sc>>24&31)<<24)|(result&0xffffff),memory_order_relaxed);
}
void flame_io_snapshot(uint32_t v[9]){
    const _Atomic uint32_t *fields[]={&callbacks,&dispatch_bad,&dispatch_last,&fs_ok,&fs_fail,&fs_first,&fs_last,&m19_ok,&m19_bad};
    for(unsigned i=0;i<9;i++)v[i]=atomic_load_explicit(fields[i],memory_order_relaxed);
}
#define WRAP(T,NAME,ARGS,CALL,P,O,GOOD) T NAME ARGS { T rv=r5_##NAME CALL; int e=errno; io_note(O,P,(GOOD),e);errno=e;return rv; }
WRAP(FILE*,flame_fopen,(const char*p,const char*m),(p,m),p,1,rv!=NULL)
WRAP(FILE*,flame_freopen,(const char*p,const char*m,FILE*f),(p,m,f),p,2,rv!=NULL)
WRAP(DIR*,flame_opendir,(const char*p),(p),p,3,rv!=NULL)
WRAP(int,flame_stat,(const char*p,struct stat*s),(p,s),p,4,rv==0)
WRAP(int,flame_remove,(const char*p),(p),p,5,rv==0)
WRAP(int,flame_mkdir,(const char*p,mode_t m),(p,m),p,6,rv==0)
WRAP(int,flame_rmdir,(const char*p),(p),p,7,rv==0)
WRAP(int,flame_rename,(const char*p,const char*q),(p,q),p,8,rv==0)
/* Only these roots+leaves have a stock/Coral reason to be absolute. ID19
 * handles stdio streams, not exported DMA FDs. Prefix comparison is on a
 * path-component boundary. The unchanged r5 guarded fopen remains authoritative. */
static bool oneleaf(const char *p) {
    return p && *p && !strchr(p,'/') && strcmp(p,".") && strcmp(p,"..") && strlen(p)<=NAME_MAX;
}
bool flame_abs19_allowed(const char*env,const char*d,const char*p,const char*m){
    if(!env||!d||!p||!m||(!*m)||
       (strcmp(env,"ADSP_LIBRARY_PATH")&&strcmp(env,"DSP_LIBRARY_PATH"))||
       strcmp(d,";"))return false;
    struct route rr;
    bool mod=strcmp(m,"r")&&strcmp(m,"rb");
    if(route(p,mod,&rr))return false;
    if(!rr.ram){
        if(mod)return false;
        if(!strcmp(rr.root,SOCROOT))return strcmp(rr.rel,".")!=0;
        return !strcmp(rr.root,FLAME_CONFIG_ROOT)&&oneleaf(rr.rel);
    }
    if(!strcmp(rr.rel,"sns_reg_version")||!strcmp(rr.rel,"sns_reg_ctrl")||
       !strcmp(rr.rel,"temp.json")||!strcmp(rr.rel,"sensors_list.txt"))return true;
    return !strncmp(rr.rel,"registry/",9)&&oneleaf(rr.rel+9);
}
