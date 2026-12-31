// SPDX-License-Identifier: Apache-2.0
// Test-only: no HAL advertising, firmware, files, sysfs writes, permissions or service restarts.
#define _GNU_SOURCE
#include "capture6.h"
#include <inttypes.h>
#include <stdio.h>
#include <time.h>
#include <sys/system_properties.h>
static int64_t now(void){struct timespec t;return clock_gettime(CLOCK_MONOTONIC,&t)?-1:(int64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static int sock0(struct sockaddr_qrtr *loc){
 int fd=socket(AF_QIPCRTR,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);if(fd<0)return -1;socklen_t n=sizeof *loc;
 if(getsockname(fd,(struct sockaddr*)loc,&n)||n!=sizeof *loc||loc->sq_family!=AF_QIPCRTR||loc->sq_node==QRTR_NODE_BCAST)goto err;
 loc->sq_port=0;if(bind(fd,(struct sockaddr*)loc,sizeof *loc))goto err;return fd;
err:;int e=errno;close(fd);errno=e;return -1;
}
static int packet(int fd,const struct sockaddr_qrtr*d,const void*p,size_t z){return sendto(fd,p,z,MSG_DONTWAIT,(const struct sockaddr*)d,sizeof *d)==(ssize_t)z?0:-1;}
static int advert(struct sockaddr_qrtr *dest){
 struct sockaddr_qrtr a={0};int fd=sock0(&a);if(fd<0)return -1;int ok=0;uint8_t m[20]={0};
 a.sq_port=QRTR_PORT_CTRL;sq_w32(m,QRTR_TYPE_NEW_LOOKUP);sq_w32(m+4,400);sq_w32(m+8,1);
 if(packet(fd,&a,m,20))goto out;int64_t start=now();if(start<0)goto out;int64_t t;
 while((t=now())>=start&&t-start<1000){
  struct pollfd p={fd,POLLIN,0};int rc=poll(&p,1,(int)(1000-(t-start)));if(rc<0&&errno==EINTR)continue;if(rc<=0)break;
  struct sockaddr_qrtr f={0};socklen_t l=sizeof f;uint8_t b[20];int n=recvfrom(fd,b,20,MSG_TRUNC|MSG_DONTWAIT,(struct sockaddr*)&f,&l);
  if(n!=20||l!=sizeof f||f.sq_family!=AF_QIPCRTR||f.sq_node!=a.sq_node||f.sq_port!=QRTR_PORT_CTRL||sq32(b)!=QRTR_TYPE_NEW_SERVER)break;
  uint32_t s=sq32(b+4),i=sq32(b+8),node=sq32(b+12),port=sq32(b+16);if(!s&&!i&&!node&&!port){ok=dest->sq_family==AF_QIPCRTR;break;}
  if(s!=400||i!=1||node==a.sq_node||node==QRTR_NODE_BCAST||!port||port>=QRTR_PORT_CTRL)break;
  if(dest->sq_family&&(node!=dest->sq_node||port!=dest->sq_port))break;*dest=(struct sockaddr_qrtr){AF_QIPCRTR,node,port};
 }
 sq_w32(m,QRTR_TYPE_DEL_LOOKUP);(void)packet(fd,&a,m,20);
out:;int e=errno;close(fd);errno=e;return ok?0:-1;
}
static int sendreq(int fd,const struct sockaddr_qrtr *dest,struct sq_buf b,unsigned txn){
 if(b.bad||b.n>256){errno=EINVAL;return -1;}uint8_t p[268]={0};
 sq_w16(p+1,txn);sq_w16(p+3,0x20);sq_w16(p+5,b.n+5);p[7]=1;sq_w16(p+8,b.n+2);sq_w16(p+10,b.n);memcpy(p+12,b.b,b.n);return packet(fd,dest,p,b.n+12);
}
static void phase(struct lane l[KS],const struct sockaddr_qrtr*d,int phase,int budget){
 struct pollfd pp[KS]={0};for(int k=0;k<KS;k++)pp[k].fd=-1;
 for(int k=0;k<KS;k++){struct lane*x=l+k;if(phase!=UID&&(!x->ok||!x->ack||x->err))continue;
  if(phase==SAMPLE&&(x->avail!=1||(x->mode!=0&&x->mode!=1)||(x->mode==0&&x->rate<=0))){printf("ssc %s no_eligible_mode_or_rate\n",kinds[k]);continue;}
  x->stage=phase;x->ack=x->cidset=x->ok=0;x->cid=0;struct sockaddr_qrtr a={0};int fd=sock0(&a);
  if(fd<0){x->err=errno;continue;}if(sendreq(fd,d,make_req(k,x,0),1)){x->err=errno;close(fd);continue;}pp[k]=(struct pollfd){fd,POLLIN,0};}
 int64_t s=now(),t;
 while(s>=0&&(t=now())>=s&&t-s<budget){
  int live=0;for(int k=0;k<KS;k++)if(pp[k].fd>=0&&!l[k].err&&(phase==SAMPLE||!(l[k].ok&&l[k].ack)))live++;
  if(!live)break;int rc=poll(pp,KS,(int)(budget-(t-s)));if(rc<0&&errno==EINTR)continue;if(rc<=0)break;
  for(int k=0;k<KS;k++){struct lane*x=l+k;if(!pp[k].revents)continue;
   if(!(pp[k].revents&POLLIN)){x->err=EIO;close(pp[k].fd);pp[k].fd=-1;continue;}
   uint8_t b[16384];struct sockaddr_qrtr f={0};socklen_t len=sizeof f;
   ssize_t n=recvfrom(pp[k].fd,b,sizeof b,MSG_TRUNC|MSG_DONTWAIT,(struct sockaddr*)&f,&len);
   if(n<0&&(errno==EINTR||errno==EAGAIN))continue;
   if(n<0||(size_t)n>sizeof b||len!=sizeof f||f.sq_family!=AF_QIPCRTR||f.sq_node!=d->sq_node||f.sq_port!=d->sq_port||feed(k,x,b,n)){x->err=n<0?errno:EPROTO;
    if(phase==SAMPLE)(void)sendreq(pp[k].fd,d,make_req(k,x,1),2);close(pp[k].fd);pp[k].fd=-1;}
  }
 }
 for(int k=0;k<KS;k++){struct lane*x=l+k;int fd=pp[k].fd;if(fd>=0){if(phase==SAMPLE&&sendreq(fd,d,make_req(k,x,1),2)&&!x->err)x->err=errno;close(fd);}
  if(x->stage==phase)printf("ssc phase=%d type=%s ack=%d matching_report=%d empty=%d errno=%d mode=%d available=%d rate=%g count=%u\n",phase,kinds[k],x->ack,x->ok,x->seen_empty,x->err,x->mode,x->avail,(double)x->rate,x->count);
 }
}
static int prop(const char*key,const char*v){char b[PROP_VALUE_MAX];return __system_property_get(key,b)>0&&!strcmp(b,v);}
int main(void){
 setvbuf(stdout,NULL,_IOLBF,0);alarm(15);
 if(!prop("ro.product.vendor.device","flame")||!prop("ro.boot.flame_sensor_registry","1")||!prop("vendor.flame.sensor.listener_registered","1")||!prop("sys.boot_completed","1")){puts("QMI skipped: not the opt-in flame boot with registered listener and completed boot");return 3;}
 struct sockaddr_qrtr d={0};errno=0;if(advert(&d)){printf("QMI unavailable: SSC service 400/1 lookup not completed under current permissions, errno=%d; no labels or permissions changed.\n",errno);return 3;}
 printf("SSC service=400 version=1 instance=0 peer=%u:%u; rotate and cover/uncover the top.\n",d.sq_node,d.sq_port);
 struct lane l[KS]={0};for(int k=0;k<KS;k++){l[k].mode=-1;l[k].avail=-1;}
 phase(l,&d,UID,1800);phase(l,&d,ATTR,2000);phase(l,&d,SAMPLE,5200);
 int all=1;for(int k=0;k<KS;k++){struct lane*x=l+k;
 int yes=x->stage==SAMPLE&&x->ack&&x->ok&&!x->err&&x->count>=(unsigned)((k==3||k==4)?2:3)&&x->last>x->first&&(k==5||x->changes);
 if(!yes)all=0;printf("SSC type=%s sample_path_verified=%d raw_count=%u first_ticks=%"PRIu64" last_ticks=%"PRIu64" accuracy=%d range=",kinds[k],yes,x->count,x->first,x->last,x->accuracy);
 if(x->count)for(int j=0;j<(k<3?3:1);j++)printf("%s%g..%g",j?",":"",(double)x->lo[j],(double)x->hi[j]);else printf("none");puts("");}
 printf("qmi_six_streams=%d ; independent of Android NDK/HIDL; no synthetic or injected samples\n",all);return all?0:4;
}
