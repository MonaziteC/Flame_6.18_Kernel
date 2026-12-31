// SPDX-License-Identifier: Apache-2.0
// Standalone bounded SSC witness. No Android sensor handles are supplied by this module.
#ifndef FLAME_CAPTURE6_H
#define FLAME_CAPTURE6_H
#include "q6wire.h"
#include <math.h>
enum { KS=6, UID=1, ATTR, SAMPLE };
static const char *const kinds[KS]={"accel","gyro","mag","ambient_light","proximity","pressure"};
struct lane {struct sq_uid uid; int mode, avail;float rate,lo[3],hi[3];int stage,ack,cidset,ok,err,accuracy,changes,seen_empty;uint64_t cid,first,last;unsigned count;};
static float fl(uint32_t bits){float x;memcpy(&x,&bits,4);return x;}
static int idof(struct sq_slice s,const char *name,struct lane*l){
 struct sq_field f;int n,typed=0,uids=0;struct sq_uid u={0};size_t sz=strlen(name);
 while((n=sq_next(&s,&f))>0){
  if(f.id==1){if(typed++||f.wire!=2||!((f.b.n==sz)||(f.b.n==sz+1&&!f.b.p[sz]))||memcmp(f.b.p,name,sz))return -1;}
  if(f.id==2){struct sq_uid v;if(f.wire!=2||sq_uid_decode(f.b,&v)||!(v.lo|v.hi)||sq_eq(v,(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP})||(uids&&!sq_eq(v,u)))return -1;u=v;uids++;}
 }
 if(n<0||typed!=1)return -1;if(!uids){l->uid=(struct sq_uid){0};l->seen_empty++;return 0;}l->uid=u;return 1;
}
// SSC returns attr -> value -> repeated data. Actual Flame proto: sint is sfixed64,
// stream_type requires an enumerated integer. Use advertised rate, at most 25 Hz.
static int attrone(struct sq_slice s, struct lane*l){
 struct sq_field f,v,d;int n,m,t,has=0;uint64_t id=~0ULL;struct sq_slice sub={0};
 while((n=sq_next(&s,&f))>0){if(f.id==1){if(has&1||f.wire)return -1;has|=1;id=f.x;}if(f.id==2){if(has&2||f.wire!=2)return -1;has|=2;sub=f.b;}}
 if(n<0||has!=3)return -1;if(id!=16&&id!=3&&id!=6)return 0;
 while((m=sq_next(&sub,&v))>0){
  if(v.id!=1)continue;if(v.wire!=2)return -1;
  while((t=sq_next(&v.b,&d))>0){
   if(id==16&&d.id==4){if(d.wire!=1||d.x>2)return -1;if(l->mode>=0&&l->mode!=(int)d.x)return -1;l->mode=(int)d.x;}
   if(id==3&&d.id==5){if(d.wire||d.x>1)return -1;if(l->avail>=0&&l->avail!=(int)d.x)return -1;l->avail=(int)d.x;}
   if(id==6&&d.id==3){if(d.wire!=5)return -1;float x=fl((uint32_t)d.x);if(!isfinite(x)||x<0)return -1;if(x>=1&&x<=25&&fabsf(x-10)<(l->rate>0?fabsf(l->rate-10):1e8f))l->rate=x;}
  }
  if(t<0)return -1;
 }return m<0?-1:0;
}
static int attrs(struct sq_slice s,struct lane*l){
 struct sq_field f;int n;while((n=sq_next(&s,&f))>0)if(f.id==1&&(f.wire!=2||attrone(f.b,l)<0))return -1;
 if(n<0)return -1;return l->mode>=0&&l->avail>=0&&(l->mode!=0||l->rate>0);
}
static int dataevent(int k, uint32_t id,uint64_t tick,struct sq_slice s,struct lane*l){
 if(k<0||k>=KS||l->stage!=SAMPLE)return -1;
 // CONFIG/ATTR/SUID events share nearby IDs; none count as a measurement.
 if(id!=(k==4?769U:1025U))return 0;
 if(!tick||tick<=l->last)return -1;
 struct sq_field f;float x[16]={0};unsigned nx=0,mask=0;int n,status=-1;unsigned near=0;
 while((n=sq_next(&s,&f))>0){
  if(k==4){if(f.id<=3){unsigned b=1u<<f.id;if(mask&b||f.wire!=0)return -1;mask|=b;if(f.id==1){if(f.x>1)return -1;near=(unsigned)f.x;}else if(f.id==2){if(f.x>UINT32_MAX)return -1;}else{if(f.x>3)return -1;status=(int)f.x;}}}
  else if(f.id==1){if((f.wire!=5&&f.wire!=2)||f.b.n%4||f.b.n/4>16-nx)return -1;for(size_t i=0;i<f.b.n;i+=4){x[nx]=fl(sq32(f.b.p+i));if(!isfinite(x[nx]))return -1;nx++;}}
  else if(f.id==2){if(status>=0||f.wire||f.x>3)return -1;status=(int)f.x;}
 }
 if(n<0||status<0)return -1;int dims=k<3?3:1;
 if(k==4){if(mask!=14)return -1;x[0]=(float)near;}else if(nx<(unsigned)dims||(k<3&&nx!=3)||(k==3&&x[0]<0)||(k==5&&x[0]<=0))return -1;
 int changed=0;for(int j=0;j<dims;j++){if(!l->count)l->lo[j]=l->hi[j]=x[j];else{if(x[j]<l->lo[j]){l->lo[j]=x[j];changed=1;}if(x[j]>l->hi[j]){l->hi[j]=x[j];changed=1;}}}
 if(!l->count)l->first=tick;l->last=tick;l->count++;l->changes+=changed;l->accuracy=status;return 1;
}
static int msg(unsigned k,struct lane*l,struct sq_slice s){
 struct sq_field f;int n,has=0;uint64_t tick=0;uint32_t id=0;struct sq_slice p={0};
 while((n=sq_next(&s,&f))>0){if(f.id>3)continue;unsigned bit=1u<<(f.id-1);if(has&bit)return -1;has|=bit;
  if(f.id==1){if(f.wire!=5)return -1;id=(uint32_t)f.x;}
  else if(f.id==2){if(f.wire!=1)return -1;tick=f.x;}else{if(f.wire!=2)return -1;p=f.b;}}
 if(n<0||has!=7||id==130)return -1;
 if(l->stage==UID)return id==768?idof(p,kinds[k],l):0;
 if(l->stage==ATTR)return id==128?attrs(p,l):0;
 return dataevent((int)k,id,tick,p,l);
}
static int report(unsigned k,struct lane*l,struct sq_slice s){
 struct sq_field f;struct sq_slice ev[80];struct sq_uid u={0};int n,have=0,q=0;
 while((n=sq_next(&s,&f))>0){if(f.id==1){if(have++||f.wire!=2||sq_uid_decode(f.b,&u))return -1;}if(f.id==2){if(f.wire!=2||q>=80)return -1;ev[q++]=f.b;}}
 if(n<0||!have||!sq_eq(u,l->stage==UID?(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP}:l->uid))return -1;
 for(int i=0;i<q;i++){int z=msg(k,l,ev[i]);if(z<0)return -1;if(z>0)l->ok=1;else if(l->stage==UID&&l->seen_empty&&!l->uid.lo&&!l->uid.hi)l->ok=0;}
 return 0;
}
static int feed(unsigned k,struct lane*l,const uint8_t *p,size_t n){
 if(k>=KS||n<7||sq16(p+5)!=n-7)return -1;struct sq_slice body={p+7,n-7},v,data={0};uint64_t cid=0;int hascid=0,seen=0,r;uint8_t tag;
 if(p[0]==2&&sq16(p+3)==0x20&&sq16(p+1)==1){struct sq_result a={0};if(l->ack||sq_response(body,&a))return -1;cid=a.client;hascid=1;l->ack=1;}
 else if(p[0]==4&&(sq16(p+3)==0x21||sq16(p+3)==0x22)){
  while((r=sq_tlv(&body,&tag,&v))>0){if(tag==1){if(hascid++||v.n!=8)return -1;cid=sq64(v.p);}if(tag==2){if(seen++||v.n<2||sq16(v.p)!=v.n-2)return -1;data=(struct sq_slice){v.p+2,v.n-2};}}
  if(r<0||!seen||!hascid)return -1;if(report(k,l,data))return -1;
 }else return -1;
 if(!hascid||(l->cidset&&l->cid!=cid))return -1;l->cid=cid;l->cidset=1;return 0;
}
static struct sq_buf make_req(unsigned k,const struct lane *l,int stop){
 struct sq_buf out={0},u={0},sc={0},rq={0},p={0};if(k>=KS){out.bad=true;return out;}
 struct sq_uid id=l->stage==UID?(struct sq_uid){SQ_LOOKUP,SQ_LOOKUP}:l->uid;
 uint32_t msgid=0;sq_f64(&u,1,id.lo);sq_f64(&u,2,id.hi);sq_nested(&out,1,&u);
 if(stop)msgid=10;
 else if(l->stage==UID){msgid=512;sq_bytes(&p,1,kinds[k],strlen(kinds[k]));sq_var(&p,2,1);sq_var(&p,3,1);sq_nested(&rq,2,&p);}
 else if(l->stage==ATTR){msgid=1;sq_var(&p,2,0);sq_nested(&rq,2,&p);}
 else if(l->stage==SAMPLE&&l->avail==1){if(l->mode==1)msgid=514;else if(l->mode==0&&isfinite(l->rate)&&l->rate>=1&&l->rate<=25){msgid=513;uint32_t bits;memcpy(&bits,&l->rate,4);sq_f32(&p,1,bits);sq_nested(&rq,2,&p);}}
 if(!msgid||!(id.lo|id.hi))out.bad=true;
 sq_f32(&out,2,msgid);sq_var(&sc,1,1);sq_var(&sc,2,1);sq_nested(&out,3,&sc);sq_nested(&out,4,&rq);return out;
}
#endif
