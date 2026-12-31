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
