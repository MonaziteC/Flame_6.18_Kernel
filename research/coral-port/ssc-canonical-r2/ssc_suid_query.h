/* SPDX-License-Identifier: Apache-2.0 */
/* Minimal fixed non-subscription SNS client request using public QMI/protobuf
 * contract already verified against actual Flame SSC. No arbitrary command. */
#ifndef FLAME_SSC_SUID_H
#define FLAME_SSC_SUID_H
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <errno.h>
#include <sys/socket.h>
#include <linux/qrtr.h>
#include <poll.h>
#include <unistd.h>
#define SQ_LOOKUP UINT64_C(0xabababababababab)
struct sq_buf {uint8_t b[256];size_t n;bool bad;};
struct sq_slice {const uint8_t*p;size_t n;};
struct sq_field {uint32_t id,wire;uint64_t x;struct sq_slice b;};
struct sq_uid {uint64_t lo,hi;};
struct sq_result {bool ack,client_present,sns_present;uint16_t result,error;uint64_t client;int32_t sns;};
static inline uint16_t sq16(const uint8_t*p){return (uint16_t)p[0]|(uint16_t)p[1]<<8;}
static inline uint32_t sq32(const uint8_t*p){return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static inline uint64_t sq64(const uint8_t*p){return sq32(p)|(uint64_t)sq32(p+4)<<32;}
static inline void sq_w16(uint8_t*p,uint16_t x){p[0]=x;p[1]=x>>8;}
static inline void sq_w32(uint8_t*p,uint32_t x){for(unsigned i=0;i<4;i++)p[i]=x>>(8*i);}
static inline void sq_w64(uint8_t*p,uint64_t x){for(unsigned i=0;i<8;i++)p[i]=x>>(8*i);}
static inline void sq_push(struct sq_buf*b,const void*p,size_t n){if(b->bad||n>sizeof b->b-b->n){b->bad=true;return;}memcpy(b->b+b->n,p,n);b->n+=n;}
static inline void sq_v(struct sq_buf*b,uint64_t x){uint8_t a[10];size_t n=0;do{a[n++]=(x&127)|(x>=128?128:0);x>>=7;}while(x);sq_push(b,a,n);}
static inline void sq_var(struct sq_buf*b,unsigned id,uint64_t x){sq_v(b,id<<3);sq_v(b,x);}
static inline void sq_f32(struct sq_buf*b,unsigned id,uint32_t x){uint8_t d[4];sq_w32(d,x);sq_v(b,(id<<3)|5);sq_push(b,d,4);}
static inline void sq_f64(struct sq_buf*b,unsigned id,uint64_t x){uint8_t d[8];sq_w64(d,x);sq_v(b,(id<<3)|1);sq_push(b,d,8);}
static inline void sq_bytes(struct sq_buf*b,unsigned id,const void*p,size_t n){sq_v(b,(id<<3)|2);sq_v(b,n);sq_push(b,p,n);}
static inline void sq_nested(struct sq_buf*b,unsigned id,const struct sq_buf*a){if(a->bad)b->bad=true;else sq_bytes(b,id,a->b,a->n);}
static inline struct sq_buf sq_request(bool accel){
 struct sq_buf inner={0},out={0},suid={0},suspend={0},req={0};
 const char*kind=accel?"accel":"registry";
 sq_bytes(&inner,1,kind,strlen(kind));sq_var(&inner,2,0);sq_var(&inner,3,accel?1:0);
 sq_f64(&suid,1,SQ_LOOKUP);sq_f64(&suid,2,SQ_LOOKUP);sq_nested(&out,1,&suid);
 sq_f32(&out,2,512);sq_var(&suspend,1,1);sq_var(&suspend,2,1);sq_nested(&out,3,&suspend);
 sq_nested(&req,2,&inner);sq_nested(&out,4,&req);return out;
}
static inline int sq_take(struct sq_slice*s,size_t n,struct sq_slice*v){
 if(n>s->n)return -1;
 *v=(struct sq_slice){s->p,n};s->p+=n;s->n-=n;return 0;
}
static inline int sq_getv(struct sq_slice*s,uint64_t*x){
 *x=0;for(unsigned i=0;i<10;i++){
  if(!s->n)return -1;
  uint8_t c=*s->p++;--s->n;if(i==9&&(c&254))return -1;
  *x|=(uint64_t)(c&127)<<(7*i);if(!(c&128))return 0;
 }return -1;
}
static inline int sq_next(struct sq_slice*s,struct sq_field*f){
 memset(f,0,sizeof *f);if(!s->n)return 0;
 uint64_t k,n;if(sq_getv(s,&k)||!(k>>3)||(k>>3)>0x1fffffff)return -1;
 f->id=(uint32_t)(k>>3);f->wire=(uint32_t)(k&7);
 switch(f->wire){
 case 0:return sq_getv(s,&f->x)?-1:1;
 case 1:if(sq_take(s,8,&f->b))return -1;f->x=sq64(f->b.p);return 1;
 case 2:return sq_getv(s,&n)||n>SIZE_MAX||sq_take(s,(size_t)n,&f->b)?-1:1;
 case 5:if(sq_take(s,4,&f->b))return -1;f->x=sq32(f->b.p);return 1;
 default:return -1;}
}
static inline bool sq_eq(struct sq_uid a,struct sq_uid b){return a.lo==b.lo&&a.hi==b.hi;}
static inline int sq_uid_decode(struct sq_slice s,struct sq_uid*u){
 struct sq_field f;unsigned seen=0;int n;*u=(struct sq_uid){0};
 while((n=sq_next(&s,&f))>0){
  if(f.id==1||f.id==2){
   unsigned v=1u<<(f.id-1);if(f.wire!=1||(seen&v))return -1;seen|=v;
   if(f.id==1)u->lo=f.x;else u->hi=f.x;
  }
 }
 return n<0||seen!=3?-1:0;
}
/* A real lookup event requires exact requested datatype and valid nonzero
 * sensor UID(s). Registry may legitimately contain multiple, accel default
 * must be unique. Empty events are not success. */
static inline int sq_suid_event(struct sq_slice s,bool accel){
 const char*kind=accel?"accel":"registry";size_t klen=strlen(kind);
 struct sq_field f;int n;bool type=false;unsigned count=0;struct sq_uid first={0};
 while((n=sq_next(&s,&f))>0){
  if(f.id==1){if(type||f.wire!=2||(f.b.n!=klen&&f.b.n!=klen+1)||
      memcmp(f.b.p,kind,klen)||(f.b.n==klen+1&&f.b.p[klen]))return -1;
   type=true;
  }else if(f.id==2){
   struct sq_uid u;if(f.wire!=2||sq_uid_decode(f.b,&u)||!(u.lo||u.hi)||sq_eq(u,(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP}))return -1;
   if(!count){first=u;count=1;}
   else if(!sq_eq(first,u))count=2;
  }
 }
 if(n<0||!type||(accel&&count>1))return -1;
 return count?1:0;
}
static inline int sq_single_event(struct sq_slice s,bool accel){
 struct sq_field f;int n;unsigned have=0;uint32_t id=0;struct sq_slice payload={0};
 while((n=sq_next(&s,&f))>0){
  if(f.id>3)continue;
  unsigned bit=1u<<(f.id-1);if(have&bit)return -1;have|=bit;
  if(f.id==1){if(f.wire!=5)return -1;id=(uint32_t)f.x;}
  else if(f.id==2){if(f.wire!=1)return -1;}
  else {if(f.wire!=2)return -1;payload=f.b;}
 }
 if(n<0||have!=7||id==130)return -1;
 return id==768?sq_suid_event(payload,accel):0;
}
static inline int sq_event(struct sq_slice s,bool accel){
 struct sq_field f;int n;struct sq_uid got={0};bool have=false;
 struct sq_slice events[64];size_t count=0;
 while((n=sq_next(&s,&f))>0){
  if(f.id==1){if(have||f.wire!=2||sq_uid_decode(f.b,&got))return -1;have=true;}
  else if(f.id==2){if(f.wire!=2||count>=64)return -1;events[count++]=f.b;}
 }
 if(n<0||!have)return -1;
 if(!sq_eq(got,(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP}))return -1;
 int result=0;
 for(size_t i=0;i<count;i++){int r=sq_single_event(events[i],accel);if(r<0||(accel&&r&&result))return -1;if(r)result=1;}
 return result;
}
static inline int sq_tlv(struct sq_slice*s,uint8_t*tag,struct sq_slice*v){
 if(!s->n)return 0;
 if(s->n<3)return -1;
 *tag=s->p[0];size_t n=sq16(s->p+1);s->p+=3;s->n-=3;
 return sq_take(s,n,v)?-1:1;
}
static inline int sq_response(struct sq_slice s,struct sq_result*r){
 struct sq_slice v;uint8_t tag;int n;*r=(struct sq_result){0};
 while((n=sq_tlv(&s,&tag,&v))>0){
  if(tag==2){if(r->ack||v.n!=4)return -1;r->ack=true;r->result=sq16(v.p);r->error=sq16(v.p+2);}
  else if(tag==0x10){if(r->client_present||v.n!=8)return -1;r->client_present=true;r->client=sq64(v.p);}
  else if(tag==0x11){if(r->sns_present||v.n!=4)return -1;r->sns_present=true;r->sns=(int32_t)sq32(v.p);}
 }
 return n<0||!r->ack||!r->client_present||r->result||r->error||(r->sns_present&&r->sns)?-1:0;
}
static inline int sq_report(struct sq_slice s,uint64_t client,bool accel){
 struct sq_slice v,payload={0};uint8_t tag;int n;bool cid=false,body=false;uint64_t got=0;
 while((n=sq_tlv(&s,&tag,&v))>0){
  if(tag==1){if(cid||v.n!=8)return -1;cid=true;got=sq64(v.p);}
  else if(tag==2){if(body||v.n<2||sq16(v.p)!=v.n-2)return -1;body=true;payload=(struct sq_slice){v.p+2,v.n-2};}
 }
 if(n<0||!cid||!body)return -1;
 return got!=client?-1:sq_event(payload,accel);
}
#ifndef HOST_TEST
/* Exactly one ephemeral QMI SSC client request per invocation. No sample
 * subscription, no data/control commands other than fixed SUID discovery. */
static int sq_lookup_once(const struct sockaddr_qrtr*d,bool accel,int64_t until,int64_t (*now)(void*)){
 int fd=socket(AF_QIPCRTR,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);if(fd<0)return -1;
 struct sockaddr_qrtr local={0};socklen_t len=sizeof local;int result=-1;
 if(getsockname(fd,(struct sockaddr*)&local,&len)||len!=sizeof local||local.sq_family!=AF_QIPCRTR)goto done;
 local.sq_port=0;if(bind(fd,(struct sockaddr*)&local,sizeof local))goto done;
 struct sq_buf b=sq_request(accel);uint8_t packet[272]={0};
 if(b.bad||b.n>sizeof packet-12)goto done;
 packet[0]=0;sq_w16(packet+1,1);sq_w16(packet+3,0x20);sq_w16(packet+5,(uint16_t)(5+b.n));
 packet[7]=1;sq_w16(packet+8,(uint16_t)(b.n+2));sq_w16(packet+10,(uint16_t)b.n);memcpy(packet+12,b.b,b.n);
 if(sendto(fd,packet,b.n+12,MSG_DONTWAIT,(const struct sockaddr*)d,sizeof *d)!=(ssize_t)(b.n+12))goto done;
 bool ack=false;uint64_t client=0;
 for(;;){
  int64_t t=now(NULL);if(t<0||t>=until){result=0;break;}
  struct pollfd f={fd,POLLIN,0};int r=poll(&f,1,(int)(until-t));
  if(r<0&&errno==EINTR)continue;
  if(r<0)goto done;
  if(!r){result=0;break;}
  if(!(f.revents&POLLIN)||f.revents&(POLLERR|POLLNVAL|POLLHUP))goto done;
  uint8_t p[12288];struct sockaddr_qrtr from={0};len=sizeof from;
  ssize_t n=recvfrom(fd,p,sizeof p,MSG_TRUNC|MSG_DONTWAIT,(struct sockaddr*)&from,&len);
  if(n<0&&(errno==EINTR||errno==EAGAIN))continue;
  if(n<7||(size_t)n>sizeof p||len!=sizeof from||from.sq_family!=AF_QIPCRTR)goto done;
  if(from.sq_node!=d->sq_node||from.sq_port!=d->sq_port)goto done;
  if(sq16(p+5)!=n-7)goto done;
  struct sq_slice body={p+7,(size_t)n-7};
  if(p[0]==2&&sq16(p+1)==1&&sq16(p+3)==0x20){
   struct sq_result a;if(ack||sq_response(body,&a))goto done;ack=true;client=a.client;
  }else if(p[0]==4&&(sq16(p+3)==0x21||sq16(p+3)==0x22)&&ack){
   int got=sq_report(body,client,accel);if(got<0)goto done;
   if(got==1){result=1;break;}
  }else goto done;
 }
done:
 close(fd);return result;
}
#endif
#endif

