/* SPDX-License-Identifier: Apache-2.0
 * Host-only scripted transport fixture. Never opens a real QRTR socket.
 * External hardware proof must be read on the device by the source adapter.
 */
#define _GNU_SOURCE
#include "suid_once.h"
#define SQ_FIXTURE
#include "inventory_contract.h"
#undef SQ_FIXTURE
#include <assert.h>
#include <stdio.h>
#include <time.h>
#include <poll.h>
#include <stdarg.h>
#define FD 77

static struct flame_ssc_snapshot expected={
    .peer={AF_QIPCRTR,7,29},.physical_epoch=3,.listener_epoch=3,
    .transport_generation=2,.physical_running=true,.unique_ssc_advert=true,
    .listener_registered=true,.native_sdsp=true};
static struct flame_suid wanted={55,66};
enum scenario { MATCH, PREACK, BAD_CID, BAD_PEER, MISSING, REVOKED, CREDIT,
                NO_ACK, EPOCH_CHANGED, STALE_QUEUED, NO_CREDIT, BOUND,
                WRONG_TXN, ACK_ERROR, WRONG_NAME };
static struct frame {uint8_t data[512];size_t n;int at;bool bad_peer;} queue[5];
static unsigned qp,qn,sends,reads,opens,closes;
static int64_t tick;
static enum scenario mode;
static struct frame *next_frame(int at)
{
    assert(qn<sizeof queue/sizeof queue[0]);
    struct frame *f=&queue[qn++];memset(f,0,sizeof *f);f->at=at;return f;
}
static void ack(int at,uint64_t cid,unsigned txn,bool fail)
{
    struct frame *f=next_frame(at);
    uint8_t *p=f->data;p[0]=2;sq_w16(p+1,txn);sq_w16(p+3,0x20);
    p[7]=2;sq_w16(p+8,4);sq_w16(p+10,fail?1:0);
    p[14]=0x10;sq_w16(p+15,8);sq_w64(p+17,cid);
    f->n=25;sq_w16(p+5,f->n-7);
}
static void event(int at,uint64_t cid,bool present,bool wrong_peer,const char *name)
{
    struct frame *f=next_frame(at);f->bad_peer=wrong_peer;
    struct sq_buf lookup={0},uid={0},body={0},e={0},event={0};
    sq_f64(&lookup,1,SQ_LOOKUP);sq_f64(&lookup,2,SQ_LOOKUP);
    sq_bytes(&body,1,name,strlen(name));
    if(present){sq_f64(&uid,1,wanted.lo);sq_f64(&uid,2,wanted.hi);sq_nested(&body,2,&uid);}
    sq_f32(&e,1,768);sq_f64(&e,2,25000);sq_nested(&e,3,&body);
    sq_nested(&event,1,&lookup);sq_nested(&event,2,&e);
    uint8_t*p=f->data;p[0]=4;sq_w16(p+3,0x21);
    p[7]=1;sq_w16(p+8,8);sq_w64(p+10,cid);
    p[18]=2;sq_w16(p+19,event.n+2);sq_w16(p+21,event.n);
    memcpy(p+23,event.b,event.n);f->n=23+event.n;sq_w16(p+5,f->n-7);
}
int __wrap_clock_gettime(clockid_t c,struct timespec *ts)
{
    assert(c==CLOCK_MONOTONIC);ts->tv_sec=tick/1000;ts->tv_nsec=tick%1000*1000000;return 0;
}
int __wrap_socket(int domain,int type,int proto)
{
    assert(domain==AF_QIPCRTR&&type==(SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK)&&proto==0);
    opens++;return FD;
}
int __wrap_getsockname(int fd,struct sockaddr *addr,socklen_t *len)
{
    assert(fd==FD&&*len>=sizeof(struct sockaddr_qrtr));
    struct sockaddr_qrtr local={AF_QIPCRTR,1,0};
    memcpy(addr,&local,sizeof local);*len=sizeof local;return 0;
}
int __wrap_bind(int fd,const struct sockaddr *a,socklen_t len)
{
    assert(fd==FD&&len==sizeof(struct sockaddr_qrtr)&&((const struct sockaddr_qrtr*)a)->sq_port==0);
    return 0;
}
ssize_t __wrap_sendto(int fd,const void *packet,size_t n,int flags,
                      const struct sockaddr *addr,socklen_t len)
{
    assert(fd==FD&&flags==MSG_DONTWAIT&&len==sizeof expected.peer&&
           !memcmp(addr,&expected.peer,len));
    assert(((const uint8_t*)packet)[0]==0&&sq16((const uint8_t*)packet+1)==1&&
           sq16((const uint8_t*)packet+3)==0x20&&sq16((const uint8_t*)packet+5)==n-7);
    sends++;
    if(mode==BOUND){tick+=6000;return n;}
    if((mode==CREDIT||mode==NO_CREDIT)&&sends==1){errno=EAGAIN;return -1;}
    return n;
}
int __wrap_poll(struct pollfd *p,nfds_t n,int ms)
{
    assert(n==1&&p->fd==FD&&p->events==POLLIN&&ms>=0);
    if(qp<qn&&queue[qp].at<=tick+ms){
        if(queue[qp].at>tick)tick=queue[qp].at;
        p->revents=POLLIN;return 1;
    }
    tick+=ms;p->revents=0;return 0;
}
ssize_t __wrap_recvfrom(int fd,void *packet,size_t cap,int flags,
                        struct sockaddr *from,socklen_t *len)
{
    assert(fd==FD&&flags==(MSG_DONTWAIT|MSG_TRUNC)&&qp<qn);
    struct frame *f=&queue[qp++];assert(f->at<=tick&&f->n<=cap);
    struct sockaddr_qrtr peer=expected.peer;if(f->bad_peer)peer.sq_port++;
    memcpy(from,&peer,sizeof peer);*len=sizeof peer;
    memcpy(packet,f->data,f->n);return f->n;
}
int __wrap_close(int fd){assert(fd==FD);closes++;return 0;}
static int snapshot(void *unused,struct flame_ssc_snapshot *s,int64_t end)
{
    (void)unused;assert(tick<end);*s=expected;
    if(++reads>1&&mode==EPOCH_CHANGED){s->physical_epoch++;s->listener_epoch++;}
    return 0;
}
static void run(enum scenario m,enum flame_suid_result want)
{
    mode=m;qp=qn=sends=reads=opens=closes=0;tick=100;
    switch(m){
    case MATCH:case EPOCH_CHANGED:ack(110,99,1,false);event(120,99,true,false,"gyro");break;
    case PREACK:event(110,99,true,false,"gyro");ack(120,99,1,false);break;
    case BAD_CID:ack(110,99,1,false);event(120,100,true,false,"gyro");break;
    case BAD_PEER:ack(110,99,1,false);event(120,99,true,true,"gyro");break;
    case MISSING:ack(110,99,1,false);event(120,99,false,false,"gyro");break;
    case REVOKED:case STALE_QUEUED:ack(110,99,1,false);event(120,99,true,false,"gyro");
        event(m==REVOKED?160:370,99,false,false,"gyro");break;
    case CREDIT:next_frame(110);ack(120,99,1,false);event(130,99,true,false,"gyro");break;
    case NO_ACK:event(120,99,true,false,"gyro");break;
    case NO_CREDIT:case BOUND:break;
    case WRONG_TXN:ack(110,99,2,false);break;
    case ACK_ERROR:ack(110,99,1,true);break;
    case WRONG_NAME:ack(110,99,1,false);event(120,99,true,false,"accel");break;
    }
    enum flame_suid_result r=flame_lookup_member(&expected,"gyro",wanted,900,snapshot,NULL);
    assert(r==want&&opens==1&&closes==1);
    assert(sends==(m==CREDIT?2u:1u));
    if(m==MATCH||m==PREACK||m==CREDIT)assert(reads==2);
}
int main(void)
{
    run(MATCH,FLAME_SUID_MATCH);run(PREACK,FLAME_SUID_MATCH);
    run(BAD_CID,FLAME_SUID_PROTOCOL);run(BAD_PEER,FLAME_SUID_PROTOCOL);
    run(MISSING,FLAME_SUID_NOT_PRESENT);run(REVOKED,FLAME_SUID_PROTOCOL);
    run(CREDIT,FLAME_SUID_MATCH);run(NO_ACK,FLAME_SUID_TIMEOUT);
    run(EPOCH_CHANGED,FLAME_SUID_CHANGED);run(STALE_QUEUED,FLAME_SUID_PROTOCOL);
    run(NO_CREDIT,FLAME_SUID_TIMEOUT);run(BOUND,FLAME_SUID_TIMEOUT);
    run(WRONG_TXN,FLAME_SUID_PROTOCOL);run(ACK_ERROR,FLAME_SUID_PROTOCOL);
    run(WRONG_NAME,FLAME_SUID_PROTOCOL);
    puts("PASS scripted SUID/QMI/credit/epoch/deadline (not hardware).");
}
