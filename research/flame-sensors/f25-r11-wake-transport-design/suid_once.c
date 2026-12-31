/* SPDX-License-Identifier: Apache-2.0 */
#define _GNU_SOURCE
#include "suid_once.h"
/* Only wire/response parsers; no sample producer. These are reviewed source
 * from the prior actual R10 catalog work, not synthetic sensor state. */
#define SQ_FIXTURE
#include "inventory_contract.h"
#undef SQ_FIXTURE
#include <limits.h>
#include <poll.h>
#include <time.h>

static int64_t mono_ms(void)
{
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)||t.tv_sec<0||
       t.tv_sec> (INT64_MAX-999)/1000) return -1;
    return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static bool same_peer(struct sockaddr_qrtr a,struct sockaddr_qrtr b)
{
    return a.sq_family==AF_QIPCRTR&&b.sq_family==AF_QIPCRTR&&
           a.sq_node==b.sq_node&&a.sq_port==b.sq_port;
}
static bool valid(const struct flame_ssc_snapshot *s)
{
    return s&&s->peer.sq_family==AF_QIPCRTR&&
           s->peer.sq_node!=QRTR_NODE_BCAST&&s->peer.sq_port>0&&
           s->peer.sq_port<QRTR_PORT_CTRL&&s->transport_generation>0&&
           s->physical_epoch==s->listener_epoch&&s->physical_running&&
           s->unique_ssc_advert&&s->listener_registered&&s->native_sdsp;
}
static bool snapshot_matches(const struct flame_ssc_snapshot *s,
                             flame_read_ssc_snapshot read,void *ctx,int64_t deadline)
{
    struct flame_ssc_snapshot live={0};
    int64_t t=mono_ms();
    if(t<0||t>=deadline||read(ctx,&live,deadline)||!valid(&live))return false;
    t=mono_ms();
    return t>=0&&t<deadline&&same_peer(live.peer,s->peer)&&
           s->physical_epoch==live.physical_epoch&&
           s->listener_epoch==live.listener_epoch&&
           s->transport_generation==live.transport_generation;
}
static bool uid_present(const struct ri_set *set,struct flame_suid uid)
{
    if(!ri_set_ready(set,1))return false;
    for(unsigned i=0;i<set->count;i++)
        if(set->uid[i].lo==uid.lo&&set->uid[i].hi==uid.hi)return true;
    return false;
}
static int request_once(int fd,const struct sockaddr_qrtr *peer,struct sq_buf request)
{
    /* Actual SNS_CLIENT_REQ QMI message0x20, one local socket per logical
     * query, txn1. An EAGAIN means not enqueued only on reviewed QRTR ABI. */
    uint8_t packet[272]={0};
    if(request.bad||request.n>sizeof packet-12){errno=EMSGSIZE;return -1;}
    sq_w16(packet+1,1);sq_w16(packet+3,0x20);sq_w16(packet+5,5+request.n);
    packet[7]=1;sq_w16(packet+8,request.n+2);sq_w16(packet+10,request.n);
    memcpy(packet+12,request.b,request.n);
    ssize_t n=sendto(fd,packet,request.n+12,MSG_DONTWAIT,
                     (const struct sockaddr*)peer,sizeof *peer);
    if(n==(ssize_t)(request.n+12))return 0;
    if(n>=0)errno=EIO;
    return -1;
}
enum flame_suid_result flame_lookup_member(const struct flame_ssc_snapshot *expected,
                                          const char *datatype,
                                          struct flame_suid uid,
                                          int64_t deadline,
                                          flame_read_ssc_snapshot read,
                                          void *ctx)
{
    int64_t now=mono_ms();
    if(!valid(expected)||!read||!datatype||!ri_name(datatype,strnlen(datatype,RI_NAME_MAX+1))
       ||!(uid.lo||uid.hi)||(uid.lo==SQ_LOOKUP&&uid.hi==SQ_LOOKUP)||now<0)
        return FLAME_SUID_INVALID;
    /* Cap worker invocation without silently extending caller's window. */
    if(now>INT64_MAX-5000)return FLAME_SUID_INVALID;
    if(deadline>now+5000)deadline=now+5000;
    if(now>=deadline)return FLAME_SUID_TIMEOUT;
    if(!snapshot_matches(expected,read,ctx,deadline))return FLAME_SUID_CHANGED;
    struct sq_buf request=ri_suid_request(datatype,false);
    if(request.bad)return FLAME_SUID_INVALID;
    int fd=socket(AF_QIPCRTR,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
    if(fd<0)return FLAME_SUID_TRANSPORT;
    enum flame_suid_result result=FLAME_SUID_TRANSPORT;
    struct sockaddr_qrtr local={0};socklen_t len=sizeof local;
    if(getsockname(fd,(struct sockaddr*)&local,&len)||len!=sizeof local||
       local.sq_family!=AF_QIPCRTR||local.sq_node==expected->peer.sq_node||
       local.sq_node==QRTR_NODE_BCAST)goto done;
    local.sq_port=0;
    if(bind(fd,(struct sockaddr*)&local,sizeof local))goto done;
    struct ri_set set={0};
    bool accepted=false,wait_credit=false;
    int64_t stable_since=-1;
    for(;;){
        now=mono_ms();
        if(now<0||now>=deadline){
            result=(set.ack&&set.seen&&!uid_present(&set,uid))
                ? FLAME_SUID_NOT_PRESENT:FLAME_SUID_TIMEOUT;
            break;
        }
        if(!accepted&&!wait_credit){
            if(!request_once(fd,&expected->peer,request))accepted=true;
            else if(errno==EAGAIN||errno==EWOULDBLOCK)wait_credit=true;
            /* No arbitrary retries on EINTR, short send, lower-layer
             * ENOBUFS, etc. A new recovery attempt needs fresh proof. */
            else break;
            now=mono_ms();
            if(now<0||now>=deadline){result=FLAME_SUID_TIMEOUT;break;}
        }
        bool candidate=false;
        if(accepted&&uid_present(&set,uid)){
            if(stable_since<0)stable_since=now;
            candidate=now-stable_since>=250;
        }else stable_since=-1;
        int64_t remain=deadline-now;
        if(stable_since>=0){
            int64_t settle=250-(now-stable_since);
            if(settle<0)settle=0;
            if(settle<remain)remain=settle;
        }
        struct pollfd p={fd,POLLIN,0};
        /* Drain already queued notifications before committing membership;
         * continuous traffic cannot extend the absolute deadline. */
        int r=poll(&p,1,(int)(remain>INT_MAX?INT_MAX:remain));
        if(r<0&&errno==EINTR)continue;
        if(r==0){
            if(candidate){result=FLAME_SUID_MATCH;break;}
            continue;
        }
        if(r<0||p.revents!=POLLIN)break;
        uint8_t packet[12288];
        struct sockaddr_qrtr source={0};len=sizeof source;
        ssize_t n=recvfrom(fd,packet,sizeof packet,MSG_DONTWAIT|MSG_TRUNC,
                           (struct sockaddr*)&source,&len);
        if(n<0&&(errno==EINTR||errno==EAGAIN))continue;
        if(n<0)break;
        if((size_t)n>sizeof packet||len!=sizeof source||
           !same_peer(source,expected->peer)){result=FLAME_SUID_PROTOCOL;break;}
        if(n==0){
            /* Precisely matching QRTR FD/peer true credit, never a QMI
             * response or successful sensor transaction. Only resubmit
             * after that credit when the previous send returned EAGAIN. */
            if(!accepted&&!wait_credit){result=FLAME_SUID_PROTOCOL;break;}
            if(wait_credit)wait_credit=false;
            continue;
        }
        if(!accepted){result=FLAME_SUID_PROTOCOL;break;}
        unsigned prev_count=set.count;
        bool prev_ready=uid_present(&set,uid);
        if(ri_suid_feed(&set,datatype,packet,(size_t)n)){
            result=FLAME_SUID_PROTOCOL;break;
        }
        if(!prev_ready||set.count!=prev_count)stable_since=-1;
    }
done:
    close(fd);
    /* Closing unsubscribes by dropping the independent real QRTR client.
     * Callback must recheck running state/listener epoch/unique advert on
     * actual transport; proof must still fit the strict deadline. */
    if(result==FLAME_SUID_MATCH&&!snapshot_matches(expected,read,ctx,deadline))
        result=FLAME_SUID_CHANGED;
    return result;
}
