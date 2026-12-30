/* SPDX-License-Identifier: Apache-2.0 */
/* Flame only, one-shot read-only SSC advertising gate. No sensor request,
 * registry writes, PAS, FastRPC opens, DSP start, or service control.
 * A genuine advertisement is not an SSC sample or a listener ACK. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <linux/openat2.h>
#include <linux/qrtr.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#ifndef HOST_TEST
#include <sys/system_properties.h>
#include <android/log.h>
#endif

#define SSC_ID 400u
#define SSC_INSTANCE 1u /* QRTR encodes version 1, instance 0. */
#define READINESS_PROP "vendor.flame.sensor.ssc_ready"
#define SEED_PROP "vendor.flame.sensor.registry_ready"
#define LEAF_DIR "devices/platform/soc@0/5c00000.remoteproc/remoteproc/remoteproc0/"
#define BUDGET_MS 25000
#define LOOKUP_MS 1500
#define WAIT_MS 200

struct advert {
    uint32_t local, node, port;
    bool have, done;
};
static uint32_t le32(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
static void put32(unsigned char *p, uint32_t x) {
    for (unsigned i=0;i<4;i++) p[i]=(unsigned char)(x>>(8*i));
}
static void lookup_packet(unsigned char out[20], uint32_t command) {
    memset(out,0,20);
    put32(out,command);put32(out+4,SSC_ID);put32(out+8,SSC_INSTANCE);
}
/* Only actual local NS notifications, exactly shaped. A missing sentinel is
 * never ready; an ambiguous match or malformed notification is fatal. */
static int consume(struct advert *a,const unsigned char *b,size_t n,uint32_t node,uint32_t port) {
    if(a->done || n!=20 || node!=a->local || port!=QRTR_PORT_CTRL || le32(b)!=QRTR_TYPE_NEW_SERVER)
        return -1;
    uint32_t svc=le32(b+4), inst=le32(b+8), dn=le32(b+12), dp=le32(b+16);
    if(!svc&&!inst&&!dn&&!dp){a->done=true;return 0;}
    if(svc!=SSC_ID||inst!=SSC_INSTANCE||dn==a->local||dn==QRTR_NODE_BCAST||
       !dp||dp>=QRTR_PORT_CTRL) return -1;
    if(a->have && (a->node!=dn||a->port!=dp)) return -1;
    a->have=true;a->node=dn;a->port=dp;return 0;
}
static int advert_result(const struct advert *a) { return a->done&&a->have?1:0; }

/* Testable orchestration. Methods return: 1=ready, 0=not ready, negative=fatal.
 * The publication can happen once and only after a second real state/seed
 * check. Waiting cannot silently turn a failed first-stage state into success. */
struct ops {
    int (*props)(void *);
    int (*state)(void *);
    int (*lookup)(void *,int64_t);
    int (*publish)(void *);
    int64_t (*now)(void *);
    int (*pause)(void *,unsigned);
};
enum fail_stage { GATE_OK=0, GATE_PROPS=1, GATE_CLOCK=2, GATE_STATE=3,
                  GATE_LOOKUP=4, GATE_RECHECK=5, GATE_PUBLISH=6, GATE_TIMEOUT=7 };
static enum fail_stage run_gate(const struct ops *o,void *ctx) {
    int64_t start=o->now(ctx);if(start<0)return GATE_CLOCK;
    int64_t end=start+BUDGET_MS;
    for(;;) {
        if(o->props(ctx)!=1)return GATE_PROPS;
        int64_t now=o->now(ctx);if(now<0)return GATE_CLOCK;if(now>=end)return GATE_TIMEOUT;
        int state=o->state(ctx);if(state<0)return GATE_STATE;
        if(state==1){
            now=o->now(ctx);if(now<0)return GATE_CLOCK;if(now>=end)return GATE_TIMEOUT;
            int64_t limit=now+LOOKUP_MS;if(limit>end)limit=end;
            int advertised=o->lookup(ctx,limit);if(advertised<0)return GATE_LOOKUP;
            if(advertised==1){
                now=o->now(ctx);if(now<0||now>=end)return GATE_TIMEOUT;
                if(o->props(ctx)!=1||o->state(ctx)!=1)return GATE_RECHECK;
                now=o->now(ctx);if(now<0||now>=end)return GATE_TIMEOUT;
                /* No operation after successful property publication is a
                 * prerequisite of readiness. Init may consume it immediately. */
                return o->publish(ctx)==1?GATE_OK:GATE_PUBLISH;
            }
        }
        if(o->pause(ctx,WAIT_MS)<0)return GATE_CLOCK;
    }
}
#ifndef HOST_TEST
#define TAG "FlameSscReady"
struct ctx {int sysfs;};
static int64_t monotonic_ms(void *unused) {
    (void)unused;struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;
    return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static int pause_ms(void *unused,unsigned ms) {
    (void)unused;struct timespec t={ms/1000,(long)(ms%1000)*1000000};
    for(;;){if(!nanosleep(&t,&t))return 0;if(errno!=EINTR)return -1;}
}
static bool prop_equals(const char *name,const char *expected) {
    char v[PROP_VALUE_MAX]={0};int n=__system_property_get(name,v);
    return n==(int)strlen(expected)&&!strcmp(v,expected);
}
static int props(void *unused) {
    (void)unused;
    return prop_equals("ro.boot.flame_sensor_registry","1")&&
           prop_equals("ro.product.vendor.device","flame")&&
           prop_equals("sys.boot_completed","1")&&prop_equals(SEED_PROP,"1")&&
           !prop_equals(READINESS_PROP,"1");
}
/* The selected ACK DTS and of_device_make_bus_id() give soc@0, and the
 * actual captured Flame remoteproc index/name is 0/slpi. No fallback to
 * different DSPs or broad /sys/class enumeration if this contract drifts. */
static int leaf(int root,const char *path,char *out,size_t cap) {
    struct open_how how={.flags=O_RDONLY|O_CLOEXEC|O_NOFOLLOW,
        .resolve=RESOLVE_BENEATH|RESOLVE_NO_SYMLINKS|RESOLVE_NO_XDEV};
    int fd=(int)syscall(SYS_openat2,root,path,&how,sizeof how);
    if(fd<0)return -1;
    struct stat st;struct statfs fs;int ret=-1;
    if(fstat(fd,&st)||fstatfs(fd,&fs))goto done;
    if(!S_ISREG(st.st_mode)||fs.f_type!=SYSFS_MAGIC){errno=EPROTO;goto done;}
    ssize_t n;
    do n=read(fd,out,cap-1);while(n<0&&errno==EINTR);
    if(n<=0||(size_t)n>=cap-1){if(n>=0)errno=EPROTO;goto done;}
    /* Both exact ACK attributes always emit one trailing newline. Reject a
     * short/incomplete value rather than accepting a valid-looking prefix. */
    if(out[n-1]!='\n'){errno=EPROTO;goto done;}
    --n;
    if(n<=0||memchr(out,'\0',(size_t)n)||memchr(out,'\n',(size_t)n)){errno=EPROTO;goto done;}
    out[n]='\0';ret=0;
done:;
    int e=errno;close(fd);errno=e;return ret;
}
static int state(void *p) {
    struct ctx *x=p;char name[48],status[48];
    if(leaf(x->sysfs,LEAF_DIR "name",name,sizeof name)) {
        /* Enumeration can be late. Any permission, label or shape failure
         * is fatal rather than an excuse to try another device. */
        return errno==ENOENT?0:-1;
    }
    if(strcmp(name,"slpi")){errno=EPROTO;return -1;}
    if(leaf(x->sysfs,LEAF_DIR "state",status,sizeof status))return errno==ENOENT?0:-1;
    if(!strcmp(status,"running"))return 1;
    if(!strcmp(status,"offline")||!strcmp(status,"suspended"))return 0;
    /* crashed/deleted/invalid/attached etc are not a readiness condition. */
    errno=EIO;return -1;
}
static int send_ctrl(int fd,const struct sockaddr_qrtr *ctrl,uint32_t command) {
    unsigned char packet[20];lookup_packet(packet,command);
    ssize_t n=sendto(fd,packet,sizeof packet,MSG_DONTWAIT,(const struct sockaddr*)ctrl,sizeof *ctrl);
    if(n<0)return -1;
    if(n!=sizeof packet){errno=EIO;return -1;}return 0;
}
static int lookup(void *unused,int64_t until) {
    (void)unused;int fd=socket(AF_QIPCRTR,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
    if(fd<0)return (errno==EAFNOSUPPORT||errno==EPROTONOSUPPORT)?-1:((errno==EAGAIN||errno==ENODEV)?0:-1);
    struct sockaddr_qrtr local={0};socklen_t len=sizeof local;
    int r=-1;bool requested=false;
    if(getsockname(fd,(struct sockaddr*)&local,&len)||len!=sizeof local||local.sq_family!=AF_QIPCRTR||
       local.sq_node==QRTR_NODE_BCAST)goto done;
    local.sq_port=0;
    if(bind(fd,(struct sockaddr*)&local,sizeof local))goto done;
    struct sockaddr_qrtr ctrl={AF_QIPCRTR,local.sq_node,QRTR_PORT_CTRL};
    if(send_ctrl(fd,&ctrl,QRTR_TYPE_NEW_LOOKUP)){
        if(errno==ENODEV||errno==EAGAIN||errno==ECONNREFUSED)r=0;
        goto done;
    }
    requested=true;struct advert a={.local=local.sq_node};
    for(;;){
        int64_t now=monotonic_ms(NULL);if(now<0)goto done;
        if(now>=until){r=0;break;}
        struct pollfd p={fd,POLLIN,0};int n=poll(&p,1,(int)(until-now));
        if(n<0&&errno==EINTR)continue;
        if(n<0)goto done;
        if(!n){r=0;break;}
        if(!(p.revents&POLLIN)||p.revents&(POLLERR|POLLNVAL|POLLHUP)){errno=EIO;goto done;}
        unsigned char b[20];struct sockaddr_qrtr from={0};len=sizeof from;
        ssize_t size=recvfrom(fd,b,sizeof b,MSG_TRUNC|MSG_DONTWAIT,(struct sockaddr*)&from,&len);
        if(size<0&&(errno==EAGAIN||errno==EINTR))continue;
        if(size<0)goto done;
        if(len!=sizeof from||from.sq_family!=AF_QIPCRTR||
          consume(&a,b,(size_t)size,from.sq_node,from.sq_port)<0){errno=EPROTO;goto done;}
        if(a.done){
            r=advert_result(&a);
            if(r==1)__android_log_print(ANDROID_LOG_INFO,TAG,
                "unique SSC advertisement service=400 version=1 instance=0 node=%u port=%u",a.node,a.port);
            break;
        }
    }
done:;
    int saved=errno;
    if(requested){
        /* Same exact lookup filter. Close also destroys our local client. */
        struct sockaddr_qrtr ctrl={AF_QIPCRTR,local.sq_node,QRTR_PORT_CTRL};
        if(send_ctrl(fd,&ctrl,QRTR_TYPE_DEL_LOOKUP)&&r==1){saved=errno;r=-1;}
    }
    close(fd);errno=saved;return r;
}
static int publish(void *unused) {
    (void)unused;
    return __system_property_set(READINESS_PROP,"1")==0?1:-1;
}
int main(int argc,char **argv) {
    (void)argv;
    if(argc!=1||getuid()!=1000||geteuid()!=1000||getgid()!=1000||getegid()!=1000)return 1;
    /* Startup is finite even if kernel IO or the property service hangs. */
    struct sigaction sa={.sa_handler=SIG_DFL};sigset_t set;
    sigemptyset(&sa.sa_mask);sigemptyset(&set);sigaddset(&set,SIGALRM);
    if(sigaction(SIGALRM,&sa,NULL)||sigprocmask(SIG_UNBLOCK,&set,NULL))return 1;
    alarm(30);
    struct ctx c={.sysfs=open("/sys",O_PATH|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW)};
    struct statfs fs;
    if(c.sysfs<0||fstatfs(c.sysfs,&fs)||fs.f_type!=SYSFS_MAGIC)return 1;
    const struct ops o={props,state,lookup,publish,monotonic_ms,pause_ms};
    enum fail_stage result=run_gate(&o,&c);
    close(c.sysfs);
    if(result!=GATE_OK){
        __android_log_print(ANDROID_LOG_ERROR,TAG,"readiness refused stage=%d errno=%d; listener not armed",result,errno);
        return 1;
    }
    __android_log_print(ANDROID_LOG_INFO,TAG,"seed and actual SLPI state plus unique SSC NS advertisement verified; only listener startup armed");
    return 0;
}
#else
#include <stdlib.h>
static void require(bool b,const char *what){if(!b){fprintf(stderr,"FAIL %s\n",what);exit(1);}printf("PASS %s\n",what);}
static void msg(unsigned char b[20],uint32_t svc,uint32_t inst,uint32_t node,uint32_t port){
    lookup_packet(b,QRTR_TYPE_NEW_SERVER);put32(b+4,svc);put32(b+8,inst);put32(b+12,node);put32(b+16,port);
}
struct fixture {int64_t time;int prop,slpi,ad,pubs,lookups,states;bool drop_seed,drop_state,force_late,fail_publish;};
static int fprop(void *p){struct fixture *f=p;return f->drop_seed&&f->lookups?0:f->prop;}
static int fstate(void *p){struct fixture *f=p;f->states++;return f->drop_state&&f->lookups?0:f->slpi;}
static int flookup(void *p,int64_t limit){struct fixture *f=p;f->lookups++;f->time=f->force_late?BUDGET_MS:limit;return f->ad;}
static int fpub(void *p){struct fixture *f=p;f->pubs++;return f->fail_publish?-1:1;}
static int64_t fnow(void *p){return ((struct fixture*)p)->time;}
static int fpause(void *p,unsigned n){((struct fixture*)p)->time+=n;return 0;}
static const struct ops fops={fprop,fstate,flookup,fpub,fnow,fpause};
static void testcase(struct fixture f,enum fail_stage expected,int pub,const char *name) {
    enum fail_stage r=run_gate(&fops,&f);
    bool no_lookup=(expected!=GATE_PROPS&&expected!=GATE_STATE&&!(expected==GATE_TIMEOUT&&!f.slpi))||f.lookups==0;
    require(r==expected&&f.pubs==pub&&no_lookup,name);
}
int main(void){
    unsigned char b[20];struct advert a={.local=1};
    lookup_packet(b,QRTR_TYPE_NEW_LOOKUP);
    require(le32(b)==10&&le32(b+4)==400&&le32(b+8)==1&&!le32(b+12)&&!le32(b+16),"exact filter and command");
    lookup_packet(b,QRTR_TYPE_DEL_LOOKUP);
    require(le32(b)==11&&le32(b+4)==400&&le32(b+8)==1,"exact deletion filter");
    msg(b,400,1,9,13);
    require(consume(&a,b,20,1,QRTR_PORT_CTRL)==0&&advert_result(&a)==0,"advertisement without sentinel cannot arm");
    msg(b,0,0,0,0);
    require(consume(&a,b,20,1,QRTR_PORT_CTRL)==0&&advert_result(&a)==1,"unique endpoint and real sentinel");
    a=(struct advert){.local=1};require(!consume(&a,b,20,1,QRTR_PORT_CTRL)&&!advert_result(&a),"empty list not ready");
    a=(struct advert){.local=1};msg(b,400,1,9,13);require(!consume(&a,b,20,1,QRTR_PORT_CTRL),"first endpoint");
    require(!consume(&a,b,20,1,QRTR_PORT_CTRL),"identical announcement is not a second endpoint");
    msg(b,400,1,10,13);require(consume(&a,b,20,1,QRTR_PORT_CTRL)<0,"ambiguous endpoint fatal");
    a=(struct advert){.local=1};msg(b,401,1,9,13);require(consume(&a,b,20,1,QRTR_PORT_CTRL)<0,"wrong service fatal");
    a=(struct advert){.local=1};msg(b,400,1,9,0);require(consume(&a,b,20,1,QRTR_PORT_CTRL)<0,"invalid port fatal");
    a=(struct advert){.local=1};msg(b,400,2,9,13);require(consume(&a,b,20,1,QRTR_PORT_CTRL)<0,"wrong version fatal");
    a=(struct advert){.local=1};msg(b,400,1,1,13);require(consume(&a,b,20,1,QRTR_PORT_CTRL)<0,"local endpoint not DSP");
    a=(struct advert){.local=1};msg(b,400,1,QRTR_NODE_BCAST,13);require(consume(&a,b,20,1,QRTR_PORT_CTRL)<0,"broadcast endpoint fatal");
    a=(struct advert){.local=1};msg(b,400,1,9,13);require(consume(&a,b,19,1,QRTR_PORT_CTRL)<0,"truncated frame fatal");
    require(consume(&a,b,20,2,QRTR_PORT_CTRL)<0,"foreign notifier fatal");
    require(consume(&a,b,20,1,13)<0,"non NS notifier fatal");
    struct fixture f={.prop=1,.slpi=1,.ad=1};
    testcase(f,GATE_OK,1,"all gates true once");
    f.prop=0;testcase(f,GATE_PROPS,0,"missing seed/opt-in no lookup/deployment");f.prop=1;
    f.slpi=-1;testcase(f,GATE_STATE,0,"wrong path/name/permission fatal");f.slpi=0;
    testcase(f,GATE_TIMEOUT,0,"SLPI never running bounded timeout");f.slpi=1;
    f.ad=-1;testcase(f,GATE_LOOKUP,0,"malformed/ambiguous lookup fatal");f.ad=0;
    testcase(f,GATE_TIMEOUT,0,"no endpoint/missing sentinel bounded retry only");f.ad=1;
    f.drop_seed=true;testcase(f,GATE_RECHECK,0,"seed revoked before publish");f.drop_seed=false;
    f.drop_state=true;testcase(f,GATE_RECHECK,0,"SLPI state change before publish");f.drop_state=false;
    f.force_late=true;testcase(f,GATE_TIMEOUT,0,"late advertisement cannot publish");f.force_late=false;
    f.fail_publish=true;testcase(f,GATE_PUBLISH,1,"legitimate publication refusal");
    puts("HOST_FIXTURES_ONLY no DSP, property, or device was accessed");return 0;
}
#endif

