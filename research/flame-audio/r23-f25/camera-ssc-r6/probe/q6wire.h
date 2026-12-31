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
#endif
