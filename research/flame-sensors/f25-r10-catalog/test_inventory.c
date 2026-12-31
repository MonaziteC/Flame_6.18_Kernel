/* SPDX-License-Identifier: Apache-2.0 */
/* Synthetic malformed and positive protocol fixtures; never device evidence. */
#define SQ_FIXTURE
#include "inventory_contract.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static unsigned tests;
#define CHECK(x) do{++tests;if(!(x)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x);abort();}}while(0)
static void put16(uint8_t*p,size_t n,uint16_t v){sq_w16(p+n,v);}
static void put32(uint8_t*p,size_t n,uint32_t v){sq_w32(p+n,v);}
static size_t ack(uint8_t*p,uint64_t cid){
 memset(p,0,25);p[0]=2;put16(p,1,1);put16(p,3,0x20);put16(p,5,18);
 p[7]=2;put16(p,8,4);p[14]=0x10;put16(p,15,8);sq_w64(p+17,cid);return 25;
}
static size_t ind(uint8_t*p,const char*name,uint64_t cid,const struct sq_uid *uids,unsigned count){
 struct sq_buf suid={0},body={0},ev={0},evs={0};
 sq_f64(&suid,1,SQ_LOOKUP);sq_f64(&suid,2,SQ_LOOKUP);sq_nested(&evs,1,&suid);
 sq_bytes(&body,1,name,strlen(name));
 for(unsigned i=0;i<count;i++){struct sq_buf u={0};sq_f64(&u,1,uids[i].lo);sq_f64(&u,2,uids[i].hi);sq_nested(&body,2,&u);}
 sq_f32(&ev,1,768);sq_f64(&ev,2,12);sq_nested(&ev,3,&body);sq_nested(&evs,2,&ev);
 assert(!evs.bad);
 memset(p,0,23);p[0]=4;put16(p,3,0x21);put16(p,5,16+evs.n);
 p[7]=1;put16(p,8,8);sq_w64(p+10,cid);p[18]=2;put16(p,19,2+evs.n);put16(p,21,evs.n);memcpy(p+23,evs.b,evs.n);return 23+evs.n;
}
static size_t align4(size_t i){return (i+3)&~(size_t)3;}
static const uint32_t types[]={65541,25,65547,65537,65546,15,20,9,10,3,11,17,19,18,22,27,65548,65553};
static size_t make_vsc(uint8_t*p,size_t *table,bool reverse){
 memset(p,0,4101);
 put32(p,0,12);put16(p,4,6);put16(p,6,8);put16(p,8,4);
 put32(p,12,8);put32(p,16,4);put32(p,20,18);
 size_t cur=24+18*4;
 for(unsigned k=0;k<18;k++){
  unsigned i=reverse?17-k:k;
  size_t vt=cur,tab=align4(vt+14);table[i]=tab;
  put16(p,vt,14);put16(p,vt+2,64);
  put16(p,vt+4,4);for(unsigned j=1;j<=4;j++)put16(p,vt+4+2*j,44+4*j);
  put32(p,24+4*k,tab-(24+4*k));put32(p,tab,tab-vt);
  size_t d=tab+4;put32(p,d,1);put32(p,d+4,types[i]+0x10000);
  put32(p,d+8,0x41200000);put32(p,d+12,0x3f800000);put32(p,d+16,0x3f000000);
  put32(p,d+20,10000);put32(p,d+24,0);put32(p,d+28,100);put32(p,d+32,100000);
  put32(p,d+36,1);put32(p,d+40,0x8000+i);cur=tab+64;
  for(unsigned j=1;j<=4;j++){
   const char*s=j==1?"Fixture":j==2?"Vendor":j==3?"fixture.type":"";
   size_t at=tab+44+4*j;put32(p,at,cur-at);size_t z=strlen(s)+1;
   put32(p,cur,z);memcpy(p+cur+4,s,z);cur=align4(cur+4+z);
  }
 }
 assert(cur<=4101);return cur;
}
int main(void){
 struct ri_db d;const char *good="accel\ngyro\nmag\nambient_light\nproximity\npressure\n";
 CHECK(!ri_db_parse((const uint8_t*)good,strlen(good),&d)&&d.n==6);
 CHECK(ri_db_parse((const uint8_t*)"accel\n",6,&d)<0);
 CHECK(ri_db_parse((const uint8_t*)good,strlen(good)-1,&d)<0);
 char bad[128];snprintf(bad,sizeof bad,"%saccel\n",good);CHECK(ri_db_parse((uint8_t*)bad,strlen(bad),&d)<0);
 snprintf(bad,sizeof bad,"%s../registry\n",good);CHECK(ri_db_parse((uint8_t*)bad,strlen(bad),&d)<0);
 struct sq_buf req=ri_suid_request("ambient_light",false);CHECK(!req.bad&&req.n>30);
 req=ri_suid_request("../bad",false);CHECK(req.bad);
 uint8_t wire[512];struct sq_uid u[3]={{1,2},{3,4},{5,6}}, rev[2]={{3,4},{1,2}};
 struct ri_set s={0},other={0};size_t n=ind(wire,"ambient_light",12,u,0);
 CHECK(!ri_suid_feed(&s,"ambient_light",wire,n)&&!ri_set_ready(&s,1));
 n=ind(wire,"ambient_light",12,u,2);CHECK(!ri_suid_feed(&s,"ambient_light",wire,n)&&!ri_set_ready(&s,1));
 n=ack(wire,12);CHECK(!ri_suid_feed(&s,"ambient_light",wire,n)&&ri_set_ready(&s,2)&&!ri_set_ready(&s,3));
 n=ack(wire,22);CHECK(!ri_suid_feed(&other,"ambient_light",wire,n));
 n=ind(wire,"ambient_light",22,rev,2);CHECK(!ri_suid_feed(&other,"ambient_light",wire,n)&&ri_set_equal(&s,&other));
 n=ind(wire,"ambient_light",12,u+1,2);CHECK(ri_suid_feed(&s,"ambient_light",wire,n)<0&&s.fault==SQ_REVOKED);
 s=(struct ri_set){0};n=ind(wire,"ambient_light",12,u,1);CHECK(!ri_suid_feed(&s,"ambient_light",wire,n));
 n=ack(wire,13);CHECK(ri_suid_feed(&s,"ambient_light",wire,n)<0&&!ri_set_ready(&s,1));
 s=(struct ri_set){0};n=ind(wire,"gyro",12,u,1);CHECK(ri_suid_feed(&s,"ambient_light",wire,n)<0);
 s=(struct ri_set){0};n=ind(wire,"ambient_light",12,u,1);CHECK(ri_suid_feed(&s,"ambient_light",wire,n-1)<0);
 static uint8_t p[4101],q[4101];size_t t[18],t2[18];
 static struct ri_vsc a,b;
 n=make_vsc(p,t,false);CHECK(!ri_vsc_parse(p,n,&a)&&ri_vsc_known_r7(&a));
 size_t m=make_vsc(q,t2,true);CHECK(!ri_vsc_parse(q,m,&b)&&ri_vsc_equal(&a,&b));
 put32(q,t2[1]+4+8,0x41000000);CHECK(!ri_vsc_parse(q,m,&b)&&!ri_vsc_equal(&a,&b));
 put32(q,t2[1]+4+8,0x7f800000);CHECK(ri_vsc_parse(q,m,&b)<0);
 m=make_vsc(q,t2,false);put32(q,t2[1]+44,0x8000);CHECK(ri_vsc_parse(q,m,&b)<0);
 m=make_vsc(q,t2,false);put32(q,t2[1]+8,0x10000+123);CHECK(!ri_vsc_parse(q,m,&b)&&!ri_vsc_known_r7(&b));
 m=make_vsc(q,t2,false);put32(q,t2[1],0x80000000);CHECK(ri_vsc_parse(q,m,&b)<0);
 m=make_vsc(q,t2,false);put32(q,20,65);CHECK(ri_vsc_parse(q,m,&b)<0);
 m=make_vsc(q,t2,false);size_t st=t2[1]+48+sq32(q+t2[1]+48);q[st+4+sq32(q+st)-1]='x';CHECK(ri_vsc_parse(q,m,&b)<0);
 m=make_vsc(q,t2,false);put32(q,0,0x7fffffff);CHECK(ri_vsc_parse(q,m,&b)<0);
 CHECK(ri_vsc_parse(p,10,&b)<0);
 /* Exhaustively cut synthetic wire at every byte before used data. Padding is
  * optional, so we require only that shorter valid results still equal full. */
 for(size_t k=0;k<n;k++){int r=ri_vsc_parse(p,k,&b);CHECK(r<0||ri_vsc_equal(&a,&b));}
 printf("PASS %u synthetic parser checks (no device response simulated as success)\n",tests);
 return 0;
}
