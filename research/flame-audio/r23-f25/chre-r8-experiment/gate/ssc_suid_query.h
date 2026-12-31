/* SPDX-License-Identifier: Apache-2.0 */
/* Bounded SUID-update discovery, never a sensor sample request using public QMI/protobuf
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
struct sq_lane { bool ack, cid_seen, raw; uint64_t cid; int observation, fault;
 struct sq_uid sensor; unsigned samples,status;uint64_t first_tick,last_tick;float vector[3]; };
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
static inline const char *sq_name(unsigned kind) { static const char *const t[]={"registry","accel","gyro"};return t[kind]; }
static inline struct sq_buf sq_request(unsigned kind){
 struct sq_buf inner={0},out={0},suid={0},suspend={0},req={0};
 const char*name=sq_name(kind);
 sq_bytes(&inner,1,name,strlen(name));sq_var(&inner,2,1);sq_var(&inner,3,kind!=0);
 sq_f64(&suid,1,SQ_LOOKUP);sq_f64(&suid,2,SQ_LOOKUP);sq_nested(&out,1,&suid);
 /* Match actual Flame stock SUID lookup: APSS=1 and WAKEUP=0. */
 sq_f32(&out,2,512);sq_var(&suspend,1,1);sq_var(&suspend,2,0);sq_nested(&out,3,&suspend);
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
static inline int sq_suid_event(struct sq_slice s,unsigned kind,struct sq_lane*l){
 const char*name=sq_name(kind);size_t klen=strlen(name);
 struct sq_field f;int n;bool type=false;unsigned count=0;struct sq_uid first={0};
 while((n=sq_next(&s,&f))>0){
  if(f.id==1){if(type||f.wire!=2||(f.b.n!=klen&&f.b.n!=klen+1)||
      memcmp(f.b.p,name,klen)||(f.b.n==klen+1&&f.b.p[klen]))return -1;
   type=true;
  }else if(f.id==2){
   struct sq_uid u;if(f.wire!=2||sq_uid_decode(f.b,&u)||!(u.lo||u.hi)||sq_eq(u,(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP}))return -1;
   if(!count){first=u;count=1;}
   else if(!sq_eq(first,u))count=2;
  }
 }
 if(n<0||!type||(kind&&count>1))return -1;
 l->sensor=first;return count?2:1; /* present versus a genuine empty 768 */
}
static inline int sq_sample(struct sq_slice s,uint64_t tick,struct sq_lane*l) {
 float vec[3];unsigned count=0,st=255;struct sq_field f;int n;
 while((n=sq_next(&s,&f))>0){
  if(f.id==1){const uint8_t*p=f.b.p;size_t z=f.b.n;
   if(!(f.wire==5||f.wire==2)||z%4||z/4>3-count)return -1;
   for(size_t i=0;i<z;i+=4){uint32_t bits=sq32(p+i);
    if((bits&0x7f800000u)==0x7f800000u)return -1;
    memcpy(&vec[count++],&bits,4);}
  }else if(f.id==2){if(f.wire||f.x>3||st!=255)return -1;st=(unsigned)f.x;}
 }
 if(n<0||count!=3||st==255||!tick||(l->samples&&tick<=l->last_tick))return -1;
 if(!l->samples)l->first_tick=tick;
 if(l->samples<65535)l->samples++;
 l->last_tick=tick;l->status=st;memcpy(l->vector,vec,sizeof vec);return 2;
}
static inline int sq_single_event(struct sq_slice s,unsigned kind,struct sq_lane*l){
 struct sq_field f;int n;unsigned have=0;uint32_t id=0;uint64_t tick=0;struct sq_slice payload={0};
 while((n=sq_next(&s,&f))>0){
  if(f.id>3)continue;
  unsigned bit=1u<<(f.id-1);if(have&bit)return -1;have|=bit;
  if(f.id==1){if(f.wire!=5)return -1;id=(uint32_t)f.x;}
  else if(f.id==2){if(f.wire!=1)return -1;tick=f.x;}
  else {if(f.wire!=2)return -1;payload=f.b;}
 }
 if(n<0||have!=7)return -1;
 if(id==130)return -2;
 if(l->raw)return id==1025?sq_sample(payload,tick,l):0;
 return id==768?sq_suid_event(payload,kind,l):0;
}
static inline int sq_event(struct sq_slice s,unsigned kind,struct sq_lane*l){
 struct sq_field f;int n;struct sq_uid got={0};bool have=false;
 struct sq_slice events[64];size_t count=0;
 while((n=sq_next(&s,&f))>0){
  if(f.id==1){if(have||f.wire!=2||sq_uid_decode(f.b,&got))return -1;have=true;}
  else if(f.id==2){if(f.wire!=2||count>=64)return -1;events[count++]=f.b;}
 }
 if(n<0||!have)return -1;
 if(!sq_eq(got,l->raw?l->sensor:(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP}))return -1;
 int result=0;
 for(size_t i=0;i<count;i++){int r=sq_single_event(events[i],kind,l);if(r<0)return r;if(r)result=r; /* latest update supersedes older list */}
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
 return n<0||!r->ack?-1:0;
}
static inline int sq_report(struct sq_slice s,uint64_t *client,unsigned kind,struct sq_lane*l){
 struct sq_slice v,payload={0};uint8_t tag;int n;bool cid=false,body=false;uint64_t got=0;
 while((n=sq_tlv(&s,&tag,&v))>0){
  if(tag==1){if(cid||v.n!=8)return -1;cid=true;got=sq64(v.p);}
  else if(tag==2){if(body||v.n<2||sq16(v.p)!=v.n-2)return -1;body=true;payload=(struct sq_slice){v.p+2,v.n-2};}
 }
 if(n<0||!cid||!body)return -1;
 *client=got;return sq_event(payload,kind,l);
}
/* One independent client/port per datatype. Pre-ACK indications are evidence
 * only after a real successful response with the SAME client ID. No sensor
 * sample configuration is ever sent. Each fd is closed when the window ends. */

enum { SQ_PROTOCOL=1, SQ_REJECT=2, SQ_DSP_ERROR=3, SQ_IO=4, SQ_REVOKED=5, SQ_READY=6 };
static inline const char *sq_status(const struct sq_lane *l) {
 if(l->fault){static const char*const s[]={"","wire","reject","dsp_err","io","revoked","ok"};return s[l->fault];}
 if(!l->ack)return l->cid_seen?"early_noack":"noack";
 return l->observation==2?"ok":l->observation==1?"empty":"ack_only";
}
static inline void sq_feed(struct sq_lane *l,unsigned kind,const uint8_t*p,size_t n) {
 if(l->fault)return;
 if(n<7||sq16(p+5)!=n-7){l->fault=SQ_PROTOCOL;return;}
 struct sq_slice body={p+7,n-7};uint64_t id=0;
 if(p[0]==2 && sq16(p+1)==1 && sq16(p+3)==0x20){
  struct sq_result a;
  if(l->ack||sq_response(body,&a)){l->fault=SQ_PROTOCOL;return;}
  if(a.result||a.error||(a.sns_present&&a.sns)){l->fault=SQ_REJECT;return;}
  if(!a.client_present){l->fault=SQ_PROTOCOL;return;}id=a.client;l->ack=true;
 } else if(p[0]==4 && (sq16(p+3)==0x21||sq16(p+3)==0x22)){
  int got=sq_report(body,&id,kind,l);
  if(got<0){l->fault=got==-2?SQ_DSP_ERROR:SQ_PROTOCOL;return;}
  if(got)l->observation=got;
 }else{l->fault=SQ_PROTOCOL;return;}
 if(l->cid_seen&&id!=l->cid){l->fault=SQ_PROTOCOL;return;}l->cid=id;l->cid_seen=true;
}
static inline bool sq_ok(const struct sq_lane *l){return !l->fault&&l->ack&&l->observation==2;}
/* Only the normal standard streaming sensor config (10 Hz, zero batching)
 * or disable addressed to the dynamically validated accel/gyro SUID. */
static inline struct sq_buf sq_stream_request(struct sq_uid uid,bool stop){
 struct sq_buf out={0},u={0},susp={0},sensor={0},req={0},batch={0};
 sq_f64(&u,1,uid.lo);sq_f64(&u,2,uid.hi);sq_nested(&out,1,&u);
 sq_f32(&out,2,stop?10:513);sq_var(&susp,1,1);sq_var(&susp,2,1);sq_nested(&out,3,&susp);
 if(!stop){sq_f32(&sensor,1,0x41200000u);sq_var(&batch,1,0);sq_nested(&req,1,&batch);sq_nested(&req,2,&sensor);}
 sq_nested(&out,4,&req);return out;
}
#ifndef SQ_FIXTURE
static int sq_send(int fd,const struct sockaddr_qrtr *dest,struct sq_buf b,unsigned txn){
 uint8_t p[272]={0};
 if(b.bad||b.n>sizeof p-12){errno=EMSGSIZE;return -1;}
 sq_w16(p+1,txn);sq_w16(p+3,0x20);sq_w16(p+5,5+b.n);p[7]=1;
 sq_w16(p+8,b.n+2);sq_w16(p+10,b.n);memcpy(p+12,b.b,b.n);
 return sendto(fd,p,b.n+12,MSG_DONTWAIT,(const struct sockaddr*)dest,sizeof *dest)==(ssize_t)(12+b.n)?0:-1;
}
static int sq_begin(const struct sockaddr_qrtr *dest,struct sq_buf b) {
 int fd=socket(AF_QIPCRTR,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);if(fd<0)return -1;
 struct sockaddr_qrtr local={0};socklen_t len=sizeof local;
 if(getsockname(fd,(struct sockaddr*)&local,&len)||len!=sizeof local||local.sq_family!=AF_QIPCRTR)goto out;
 local.sq_port=0;if(bind(fd,(struct sockaddr*)&local,sizeof local))goto out;
 if(!sq_send(fd,dest,b,1))return fd;
out:;int saved=errno;close(fd);errno=saved;return -1;
}
static void sq_recv(struct sq_lane *l,int fd,unsigned kind,const struct sockaddr_qrtr*d){
 uint8_t p[12288];struct sockaddr_qrtr from={0};socklen_t len=sizeof from;
 ssize_t n=recvfrom(fd,p,sizeof p,MSG_DONTWAIT|MSG_TRUNC,(struct sockaddr*)&from,&len);
 if(n<0&&(errno==EINTR||errno==EAGAIN))return;
 if(n<0){l->fault=SQ_IO;return;}
 if((size_t)n>sizeof p||len!=sizeof from||from.sq_family!=AF_QIPCRTR||
    from.sq_node!=d->sq_node||from.sq_port!=d->sq_port){l->fault=SQ_PROTOCOL;return;}
 sq_feed(l,kind,p,(size_t)n);
}
#endif
#endif
