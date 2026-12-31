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
#define BUDGET_MS 18000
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
#include "flame_slpi_contract.h"
#include "ssc_suid_query.h"
#include "flame_early_decisions.h"
#include <sys/xattr.h>
#define TAG "FlameSscReady"
struct ctx {int sysfs;struct sockaddr_qrtr endpoint;};
static int64_t monotonic_ms(void *unused) {
    (void)unused;struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;
    return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static int pause_ms(void *unused,unsigned ms) {
    (void)unused;struct timespec t={ms/1000,(long)(ms%1000)*1000000};
    for(;;){if(!nanosleep(&t,&t))return 0;if(errno!=EINTR)return -1;}
}
static int props(void *unused) {
    (void)unused;
    return pre_boot_seed()&&!prop_is(SSC_READY_PROP,"1");
}
static int native_sdsp(void);
static int state(void *p) {
    struct ctx *x=p;char status[48];
    /* The F15 post-fs-data sequence alone starts SLPI. Inspect the
     * canonical physical name and state; never require the separate
     * manual-start worker or its property, and never write sysfs. */
    if(sys_leaf(x->sysfs,SLPI_NAME,status,sizeof status,NULL))return errno==ENOENT?0:-1;
    if(strcmp(status,"slpi")){errno=EPROTO;return -1;}
    if(sys_leaf(x->sysfs,SLPI_STATE,status,sizeof status,NULL))return errno==ENOENT?0:-1;
    if(!strcmp(status,"running"))return native_sdsp();
    if(!strcmp(status,"offline")||!strcmp(status,"suspended"))return 0;
    errno=EIO;return -1;
}
static int native_sdsp(void) {
    const char *path="/dev/fastrpc-sdsp", *label="u:object_r:vendor_flame_sdsp_rpc_device:s0";
    struct stat a,b;char context[96];
    if(lstat(path,&a))return errno==ENOENT?0:-1;
    if(!S_ISCHR(a.st_mode)||(a.st_mode&07777)!=0400||a.st_uid!=1000||a.st_gid!=1000){errno=EPROTO;return -1;}
    ssize_t n=lgetxattr(path,"security.selinux",context,sizeof context);
    if(n<0)return -1;
    if(!((size_t)n==strlen(label)||((size_t)n==strlen(label)+1&&!context[n-1]))||memcmp(context,label,strlen(label))||
       lstat(path,&b)||a.st_dev!=b.st_dev||a.st_ino!=b.st_ino||a.st_rdev!=b.st_rdev){errno=EPROTO;return -1;}
    return 1;
}
static int send_ctrl(int fd,const struct sockaddr_qrtr *ctrl,uint32_t command) {
    unsigned char packet[20];lookup_packet(packet,command);
    ssize_t n=sendto(fd,packet,sizeof packet,MSG_DONTWAIT,(const struct sockaddr*)ctrl,sizeof *ctrl);
    if(n<0)return -1;
    if(n!=sizeof packet){errno=EIO;return -1;}return 0;
}
static int lookup(void *unused,int64_t until) {
    struct ctx *ctx=unused;int fd=socket(AF_QIPCRTR,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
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
            if(r==1){ctx->endpoint=(struct sockaddr_qrtr){AF_QIPCRTR,a.node,a.port};
                __android_log_print(ANDROID_LOG_INFO,TAG,"unique SSC advertisement service=400 version=1 instance=0 node=%u port=%u",a.node,a.port);}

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
/* R6: observe three finite discovery registrations concurrently from the
 * existing gate domain; no HAL restart. All UDP-like QRTR clients are closed
 * at exit; no sensor is enabled. Snapshot survives normal logcat rollover. */
#define SQ_SNAPSHOT "vendor.flame.sensor.suid_observed"
static void snapshot(const struct sq_lane lanes[3],const char *phase) {
    char v[92];snprintf(v,sizeof v,"%s:r=%s,a=%s,g=%s",phase,sq_status(lanes),sq_status(lanes+1),sq_status(lanes+2));
    if(__system_property_set(SQ_SNAPSHOT,v))__android_log_print(ANDROID_LOG_WARN,TAG,"snapshot refused: %s",v);
    __android_log_print(ANDROID_LOG_INFO,TAG,"SUID (not samples) %s",v);
}
static bool link_live(struct ctx*c){
 return pre_boot_seed()&&state(c)==1&&prop_is(LISTENER_PROP,"1")&&prop_is("init.svc.vendor.sensors","running");
}
/* A small diagnostic in parallel on the two genuine SUIDs. This neither
 * supplies samples to Android nor controls HAL admission. Closing each client
 * releases all requests (send disable first; no claim it was acknowledged). */
static void raw_window(struct ctx*c,const struct sq_lane found[3],int64_t end){
 const char *keys[]={"vendor.flame.sensor.ssc_accel","vendor.flame.sensor.ssc_gyro"};
 struct sq_lane l[2]={{0}};struct pollfd pf[2];int stop[2]={-1,-1};
 int64_t now=monotonic_ms(NULL),limit=now+2000;if(limit>end)limit=end;
 if(now<0||now>=limit||!link_live(c))return;
 for(unsigned i=0;i<2;i++){
   l[i].sensor=found[i+1].sensor;l[i].raw=true;
   pf[i]=(struct pollfd){sq_begin(&c->endpoint,sq_stream_request(l[i].sensor,false)),POLLIN,0};
   if(pf[i].fd<0)l[i].fault=SQ_IO;
 }
 while((now=monotonic_ms(NULL))>=0&&now<limit&&link_live(c)){
   bool done=true;for(unsigned i=0;i<2;i++)if(!l[i].fault&&!(l[i].ack&&l[i].samples>=3))done=false;
   if(done)break;
   int ms=limit-now>250?250:(int)(limit-now);int rc=poll(pf,2,ms);
   if(rc<0&&errno==EINTR)continue;
   if(rc<0)break;
   for(unsigned i=0;i<2;i++){
     if(!pf[i].revents)continue;
     if(pf[i].revents!=POLLIN)l[i].fault=SQ_IO;
     else sq_recv(&l[i],pf[i].fd,i+1,&c->endpoint);
     if(l[i].fault){stop[i]=sq_send(pf[i].fd,&c->endpoint,sq_stream_request(l[i].sensor,true),2);close(pf[i].fd);pf[i].fd=-1;}
   }
 }
 for(unsigned i=0;i<2;i++){
   if(pf[i].fd>=0){stop[i]=sq_send(pf[i].fd,&c->endpoint,sq_stream_request(l[i].sensor,true),2);close(pf[i].fd);}
   char v[92];bool valid=l[i].ack&&!l[i].fault&&l[i].samples>=3;
   if(valid)snprintf(v,sizeof v,"ok/%u/%llx/%llx/%u/%.4g,%.4g,%.4g",l[i].samples,
     (unsigned long long)l[i].first_tick,(unsigned long long)l[i].last_tick,l[i].status,
     (double)l[i].vector[0],(double)l[i].vector[1],(double)l[i].vector[2]);
   else snprintf(v,sizeof v,"fail/%s/%u",sq_status(l+i),l[i].samples);
   if(__system_property_set(keys[i],v))__android_log_print(ANDROID_LOG_WARN,TAG,"raw status property refused");
   __android_log_print(ANDROID_LOG_INFO,TAG,"raw %s %s disable_send=%d (no disable ACK claim)",sq_name(i+1),v,stop[i]);
 }
}
static int watch_suids(struct ctx*c,int64_t until) {
    struct pollfd pf[3];struct sq_lane lanes[3]={{0}};int ok=0;const char*why="end";
    for(unsigned i=0;i<3;i++){pf[i]=(struct pollfd){sq_begin(&c->endpoint,sq_request(i)),POLLIN,0};if(pf[i].fd<0)lanes[i].fault=SQ_IO;}
    snapshot(lanes,"start");
    for(;;){
      int64_t t=monotonic_ms(NULL);
      if(t<0||t>=until){why=t<0?"clock":"timeout";break;}
      if(!link_live(c)){
        why="guard";break;
      }
      unsigned faults=0,ready=0;for(unsigned i=0;i<3;i++){faults+=!!lanes[i].fault;ready+=sq_ok(lanes+i);}
      if(ready==3){ok=1;why="ready";break;}
      if(ready+faults==3){why="failed";break;}
      int ms=until-t>500?500:(int)(until-t);
      int n=poll(pf,3,ms);
      if(n<0&&errno==EINTR)continue;
      if(n<0){why="poll";break;}
      bool changed=false;
      for(unsigned i=0;i<3;i++){
        if(!pf[i].revents)continue;
        const char *prev=sq_status(lanes+i);
        if(pf[i].revents!=POLLIN)lanes[i].fault=SQ_IO;
        else sq_recv(lanes+i,pf[i].fd,i,&c->endpoint);
        changed|=strcmp(prev,sq_status(lanes+i))!=0;
        if(lanes[i].fault){close(pf[i].fd);pf[i].fd=-1;}
      }
      if(changed)snapshot(lanes,"wait");
    }
    for(unsigned i=0;i<3;i++)if(pf[i].fd>=0)close(pf[i].fd);
    snapshot(lanes,why);if(ok)raw_window(c,lanes,until);return ok;
}
static int publish(void *unused) {
    (void)unused;
    if(native_sdsp()!=1)return -1;
    return __system_property_set(SSC_READY_PROP,"1")==0?1:-1;
}
int main(int argc,char **argv) {
    /* A separate process in the existing gate domain holds no FD and
     * never touches firmware, DSP, SELinux or even Android properties. */
    if(argc==2&&!strcmp(argv[1],"--deadline")){
        if(getuid()!=1000||geteuid()!=1000||getgid()!=1000||getegid()!=1000)return 1;
        return pause_ms(NULL,50000)!=0;
    }
    bool waiter=argc==2&&!strcmp(argv[1],"--wait");
    if((argc!=1&&!waiter)||getuid()!=1000||geteuid()!=1000||getgid()!=1000||getegid()!=1000)return 1;
    /* Startup is finite even if kernel IO or the property service hangs. */
    struct sigaction sa={.sa_handler=SIG_DFL};sigset_t set;
    sigemptyset(&sa.sa_mask);sigemptyset(&set);sigaddset(&set,SIGALRM);
    if(sigaction(SIGALRM,&sa,NULL)||sigprocmask(SIG_UNBLOCK,&set,NULL))return 1;
    alarm(waiter?34:22);
    struct ctx c={.sysfs=sys_root()};
    if(c.sysfs<0)return 1;
    if(waiter){
        int64_t now=monotonic_ms(NULL);if(now<0)goto wait_fail;
        int64_t end=now+30000;
        const char *stage="seed/start/advert";
        if(!pre_boot_seed()||state(&c)!=1||!prop_is(SSC_READY_PROP,"1"))goto phase_fail;
        /* Do not wait first reverse callback before actual normal SUID query.
         * Registration ACK + eventfd were produced by the real listener. */
        stage="listener register ACK";
        __android_log_print(ANDROID_LOG_INFO,TAG,"waiter: bounded real listener ACK");
        while(!prop_is(LISTENER_PROP,"1")){
            now=monotonic_ms(NULL);if(now<0||now>=end-12000||!pre_boot_seed()||state(&c)!=1)goto phase_fail;
            if(pause_ms(NULL,100))goto phase_fail;
        }
        stage="listener still running / actual SDSP";
        if(!prop_is("init.svc.vendor.sensors","running")||state(&c)!=1||native_sdsp()!=1)goto phase_fail;
        stage="unique SSC endpoint";
        now=monotonic_ms(NULL);if(now<0||now>=end-10000||lookup(&c,now+1500)!=1)goto phase_fail;
        /* R5 used non-updating one-shot snapshots: late registrations were
         * invisible to those connections. Preserve the 18 s total QMI budget. */
        stage="bounded registry, accel and gyro SUIDs";
        now=monotonic_ms(NULL);
        if(now<0||now>=end||!watch_suids(&c,now+18000<end?now+18000:end))goto phase_fail;
        stage="final stable listener + seed + SLPI";
        const char *target=flame_finish_target(true,true,pre_boot_seed()&&state(&c)==1,
             prop_is(LISTENER_PROP,"1"),prop_is("init.svc.vendor.sensors","running"));
        if(strcmp(target,"vendor.flame-ssc-wait"))goto phase_fail;
        stage="finish selector publication";
        if(__system_property_set("vendor.flame.sensor.finish_stop_service",target))goto phase_fail;
        __android_log_print(ANDROID_LOG_INFO,TAG,"registered native listener and genuine registry/accel/gyro SUIDs before HAL; direct samples reported separately");
        close(c.sysfs);return 0;
phase_fail:
        __android_log_print(ANDROID_LOG_ERROR,TAG,"early waiter failed stage=%s errno=%d; ordinary HAL fallback; no SUID acceptance",stage,errno);
wait_fail:
        close(c.sysfs);return 1;
    }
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

