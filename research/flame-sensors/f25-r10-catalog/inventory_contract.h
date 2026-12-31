/* SPDX-License-Identifier: Apache-2.0
 * Read-only inventory contract. No sensor registration, data requests,
 * calibration or persistent writes. All fixtures are synthetic; actual VSC
 * response is not yet captured. Stock binary sources pinned in EVIDENCE.md.
 */
#ifndef FLAME_INVENTORY_CONTRACT_H
#define FLAME_INVENTORY_CONTRACT_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <limits.h>
#include "r7_ssc_wire.h"
#define RI_NAME_MAX 63
#define RI_TYPES_MAX 48
#define RI_UID_MAX 32
#define RI_VSC_MAX 64
#define RI_STR_MAX 128
struct ri_db { unsigned n; char names[RI_TYPES_MAX][RI_NAME_MAX+1]; };
static inline bool ri_name(const char *s, size_t n) {
 if(!s||!n||n>RI_NAME_MAX)return false;
 for(size_t i=0;i<n;i++)if(!((s[i]>='a'&&s[i]<='z')||(s[i]>='0'&&s[i]<='9')||s[i]=='_'))return false;
 return true;
}
/* Stock init_mandatory_list_db uses getline; accept genuine RAM file only.
 * Missing/empty, malformed names, duplicate lines or missing six known raw
 * datatypes fail closed. Never write this file or invent membership. */
static inline int ri_db_parse(const uint8_t *p,size_t n,struct ri_db *d) {
 static const char *const raw[]={"accel","gyro","mag","ambient_light","proximity","pressure"};
 if(!p||!d||!n||n>4096||p[n-1]!='\n')return -1;
 memset(d,0,sizeof *d);size_t at=0;
 while(at<n){size_t end=at;while(end<n&&p[end]!='\n')end++;
  size_t len=end-at;
  if(d->n==RI_TYPES_MAX||!ri_name((const char*)p+at,len))return -1;
  for(unsigned j=0;j<d->n;j++)if(strlen(d->names[j])==len&&!memcmp(d->names[j],p+at,len))return -1;
  memcpy(d->names[d->n],p+at,len);d->names[d->n++][len]=0;at=end+1;
 }
 for(unsigned k=0;k<sizeof raw/sizeof raw[0];k++){bool got=false;for(unsigned j=0;j<d->n;j++)if(!strcmp(raw[k],d->names[j]))got=true;if(!got)return -1;}
 return 0;
}
struct ri_set { bool ack,cid_seen,seen; uint64_t cid; int fault; unsigned count; struct sq_uid uid[RI_UID_MAX]; };
static inline int ri_uid_cmp(struct sq_uid a,struct sq_uid b){return a.hi<b.hi?-1:a.hi>b.hi?1:a.lo<b.lo?-1:a.lo>b.lo?1:0;}
static inline struct sq_buf ri_suid_request(const char*name,bool default_only) {
 struct sq_buf inner={0},out={0},suid={0},susp={0},req={0};size_t len=strlen(name);
 if(!ri_name(name,len)){out.bad=true;return out;}
 sq_bytes(&inner,1,name,len);sq_var(&inner,2,1);sq_var(&inner,3,default_only);
 sq_f64(&suid,1,SQ_LOOKUP);sq_f64(&suid,2,SQ_LOOKUP);sq_nested(&out,1,&suid);
 sq_f32(&out,2,512);sq_var(&susp,1,1);sq_var(&susp,2,0);sq_nested(&out,3,&susp);
 sq_nested(&req,2,&inner);sq_nested(&out,4,&req);return out;
}
static inline int ri_suid_payload(struct sq_slice s,const char*name,struct ri_set*l) {
 struct sq_field f;int n;bool type=false;unsigned count=0;struct sq_uid uids[RI_UID_MAX];size_t len=strlen(name);
 while((n=sq_next(&s,&f))>0) {
  if(f.id==1){if(type||f.wire!=2||(f.b.n!=len&&f.b.n!=len+1)||memcmp(f.b.p,name,len)||(f.b.n==len+1&&f.b.p[len]))return -1;type=true;}
  else if(f.id==2){struct sq_uid u;if(f.wire!=2||sq_uid_decode(f.b,&u)||!(u.lo||u.hi)||sq_eq(u,(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP}))return -1;
   unsigned j=0;while(j<count&&ri_uid_cmp(uids[j],u)<0)j++;
   if(j<count&&sq_eq(uids[j],u))continue; /* exact duplicates, one identity */
   if(count==RI_UID_MAX)return -1;
   memmove(uids+j+1,uids+j,(count-j)*sizeof *uids);uids[j]=u;count++;
  }
 }
 if(n<0||!type)return -1;
 /* Initial empty is allowed while converging; removal after a real set is a
  * recovery failure, not a reusable old snapshot. */
 if(l->seen&&l->count){
  for(unsigned i=0;i<l->count;i++){bool kept=false;for(unsigned j=0;j<count;j++)if(sq_eq(l->uid[i],uids[j]))kept=true;if(!kept){l->fault=SQ_REVOKED;return -1;}}
 }
 l->seen=true;l->count=count;memcpy(l->uid,uids,count*sizeof *uids);return 0;
}
static inline int ri_suid_ind(struct sq_slice s,const char*name,struct ri_set*l,uint64_t*cid) {
 struct sq_slice v,payload={0};uint8_t tag;int n;bool have_id=false,have_body=false;
 while((n=sq_tlv(&s,&tag,&v))>0){
  if(tag==1){if(have_id||v.n!=8)return -1;have_id=true;*cid=sq64(v.p);}
  else if(tag==2){if(have_body||v.n<2||(size_t)sq16(v.p)!=v.n-2)return -1;have_body=true;payload=(struct sq_slice){v.p+2,v.n-2};}
 }
 if(n<0||!have_id||!have_body)return -1;
 struct sq_field f;bool got_uid=false;struct sq_uid uid={0};struct sq_slice ev[64];unsigned ne=0;
 while((n=sq_next(&payload,&f))>0){
  if(f.id==1){if(got_uid||f.wire!=2||sq_uid_decode(f.b,&uid))return -1;got_uid=true;}
  else if(f.id==2){if(f.wire!=2||ne==64)return -1;ev[ne++]=f.b;}
 }
 if(n<0||!got_uid||!sq_eq(uid,(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP}))return -1;
 for(unsigned i=0;i<ne;i++){
  unsigned have=0;uint32_t id=0;struct sq_slice body={0};
  while((n=sq_next(&ev[i],&f))>0){if(f.id>3)continue;unsigned bit=1u<<(f.id-1);if(have&bit)return -1;have|=bit;
   if(f.id==1){if(f.wire!=5)return -1;id=(uint32_t)f.x;}
   else if(f.id==2){if(f.wire!=1)return -1;}
   else{if(f.wire!=2)return -1;body=f.b;}}
  if(n<0||have!=7||id==130)return -1;
  if(id==768&&ri_suid_payload(body,name,l))return -1;
 }
 return 0;
}
static inline int ri_suid_feed(struct ri_set*l,const char*name,const uint8_t*p,size_t n) {
 if(l->fault||n<7||(size_t)sq16(p+5)!=n-7)goto fail;
 struct sq_slice b={p+7,n-7};uint64_t cid=0;
 if(p[0]==2&&sq16(p+1)==1&&sq16(p+3)==0x20){
  struct sq_result r;if(l->ack||sq_response(b,&r)||r.result||r.error||!r.client_present||(r.sns_present&&r.sns))goto fail;
  l->ack=true;cid=r.client;
 }else if(p[0]==4&&(sq16(p+3)==0x21||sq16(p+3)==0x22)){
  if(ri_suid_ind(b,name,l,&cid))goto fail;
 }else goto fail;
 if(l->cid_seen&&l->cid!=cid)goto fail;
 l->cid_seen=true;l->cid=cid;return 0;
fail:if(!l->fault)l->fault=SQ_PROTOCOL;return -1;
}
static inline bool ri_set_equal(const struct ri_set*a,const struct ri_set*b){
 if(!a->count||a->count!=b->count)return false;
 for(unsigned i=0;i<a->count;i++)if(!sq_eq(a->uid[i],b->uid[i]))return false;
 return true;
}
static inline bool ri_set_ready(const struct ri_set*l,unsigned min){return !l->fault&&l->ack&&l->cid_seen&&l->seen&&l->count>=min;}
/* VSC 364 GET_SENSOR_LIST(1) response is FlatBuffers in QMI raw body.
 * From stock libvsc.so HubLink::getSensorList 0x411c, root slot0 vector,
 * each sensor table slot0 inline struct (44 bytes), slots1..4 NUL-terminated
 * string vectors. Validate every bound, signed vtable offset, duplicate
 * handle, sensor descriptors, finite floats. No generated schema assumed. */
struct ri_vsc_row {
 uint32_t handle,type,version,range_bits,res_bits,power_bits,min_delay,fifo_reserved,fifo_max,max_delay,flags;
 char name[RI_STR_MAX],vendor[RI_STR_MAX],string_type[RI_STR_MAX],permission[RI_STR_MAX];
};
struct ri_vsc {unsigned count;struct ri_vsc_row row[RI_VSC_MAX];};
static inline bool ri_bounds(size_t n,size_t off,size_t z){return off<=n&&z<=n-off;}
static inline bool ri_add(size_t a,size_t b,size_t n,size_t*out){if(a>n||b>n-a)return false;*out=a+b;return true;}
static inline bool ri_follow(const uint8_t*p,size_t n,size_t at,size_t*out){
 if(!ri_bounds(n,at,4))return false;
 uint32_t v=sq32(p+at);return v>=4&&ri_add(at,v,n,out)&&ri_bounds(n,*out,4);
}
/* 1 present, 0 optional absent, -1 malformed. */
static inline int ri_field(const uint8_t*p,size_t n,size_t tbl,unsigned slot,size_t bytes,size_t*out){
 if(!ri_bounds(n,tbl,4))return -1;
 int32_t d=(int32_t)sq32(p+tbl);if(!d)return -1;
 int64_t vo=(int64_t)tbl-(int64_t)d;
 if(vo<0||(uint64_t)vo>SIZE_MAX)return -1;
 size_t v=(size_t)vo;if(!ri_bounds(n,v,4))return -1;
 uint16_t vs=sq16(p+v),os=sq16(p+v+2);
 if(vs<4||(vs&1)||os<4||!ri_bounds(n,v,vs)||!ri_bounds(n,tbl,os))return -1;
 size_t entry=4+2u*slot;if(entry+2>vs)return 0;
 uint16_t f=sq16(p+v+entry);if(!f)return 0;
 if(f<4||f>os||bytes>(size_t)os-f||!ri_add(tbl,f,n,out)||!ri_bounds(n,*out,bytes))return -1;
 return 1;
}
static inline int ri_str(const uint8_t*p,size_t n,size_t tbl,unsigned slot,char out[RI_STR_MAX],bool required){
 size_t f,v;int r=ri_field(p,n,tbl,slot,4,&f);out[0]=0;
 if(r==0)return required?-1:0;
 if(r<0||!ri_follow(p,n,f,&v))return -1;
 uint32_t z=sq32(p+v);if(!z||z>RI_STR_MAX||!ri_bounds(n,v+4,z)||p[v+4+z-1])return -1;
 for(uint32_t i=0;i+1<z;i++)if(p[v+4+i]<32||p[v+4+i]>126)return -1;
 if(required&&z==1)return -1;
 memcpy(out,p+v+4,z);return 0;
}
static inline bool ri_float(uint32_t x){return (x&0x7f800000u)!=0x7f800000u;}
static inline int ri_vsc_parse(const uint8_t*p,size_t n,struct ri_vsc *out){
 if(!p||!out||n<8||n>4101)return -1;
 memset(out,0,sizeof *out);size_t root,f,v;
 if(!ri_follow(p,n,0,&root)||ri_field(p,n,root,0,4,&f)!=1||!ri_follow(p,n,f,&v))return -1;
 uint32_t count=sq32(p+v);
 if(!count||count>RI_VSC_MAX||!ri_bounds(n,v+4,(size_t)count*4))return -1;
 for(unsigned i=0;i<count;i++){
  size_t t,d;if(!ri_follow(p,n,v+4+4u*i,&t)||ri_field(p,n,t,0,44,&d)!=1)return -1;
  struct ri_vsc_row*r=&out->row[i];r->version=sq32(p+d);uint32_t type=sq32(p+d+4);
  if(type<0x10000u)return -1;
  r->type=type-0x10000u;r->range_bits=sq32(p+d+8);r->res_bits=sq32(p+d+12);r->power_bits=sq32(p+d+16);
  r->min_delay=sq32(p+d+20);r->fifo_reserved=sq32(p+d+24);r->fifo_max=sq32(p+d+28);
  r->max_delay=sq32(p+d+32);r->flags=sq32(p+d+36);r->handle=sq32(p+d+40);
  if(!r->handle||!r->type||!ri_float(r->range_bits)||!ri_float(r->res_bits)||!ri_float(r->power_bits)||r->fifo_reserved>r->fifo_max)return -1;
  for(unsigned j=0;j<i;j++)if(out->row[j].handle==r->handle)return -1;
  if(ri_str(p,n,t,1,r->name,true)||ri_str(p,n,t,2,r->vendor,true)||ri_str(p,n,t,3,r->string_type,true)||ri_str(p,n,t,4,r->permission,false))return -1;
 }
 out->count=count;
 return 0;
}
/* Real R7 NDK inventory, not synthetic generated HAL descriptors.
 * Require same 18 VSC handle/type identity pairs only. Full sensor descriptor
 * equivalence additionally requires captured same-boot prior actual list. */
static inline bool ri_vsc_known_r7(const struct ri_vsc*l){
 static const uint32_t t[]={65541,25,65547,65537,65546,15,20,9,10,3,11,17,19,18,22,27,65548,65553};
 if(l->count!=sizeof t/sizeof t[0])return false;
 for(unsigned i=0;i<sizeof t/sizeof t[0];i++){
  bool yes=false;for(unsigned j=0;j<l->count;j++)if(l->row[j].handle==0x8000u+i&&l->row[j].type==t[i])yes=true;
  if(!yes)return false;
 }
 return true;
}
/* Compare full actual descriptors; order-independent. Never use stale rows
 * as success when a real current inventory is missing. */
static inline bool ri_vsc_equal(const struct ri_vsc*a,const struct ri_vsc*b){
 if(!a->count||a->count!=b->count)return false;
 for(unsigned i=0;i<a->count;i++){bool found=false;for(unsigned j=0;j<b->count;j++)
  if(a->row[i].handle==b->row[j].handle&&memcmp(&a->row[i],&b->row[j],sizeof a->row[i])==0)found=true;
 if(!found)return false;}
 return true;
}
#endif
