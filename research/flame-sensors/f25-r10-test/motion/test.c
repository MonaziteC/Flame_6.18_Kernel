// SPDX-License-Identifier: Apache-2.0
#include <assert.h>
#include <stdio.h>
#include "sample.h"
static void add(struct stream *s,int h,int t,int size,int64_t ts,float v){float a[6]={v,1,2,3,4,5};observe(s,h,t,size,104,ts,3000000000LL,a);}
int main(void){
 struct stream s={.type=1,.handle=7,.dims=3,.start=1000000000LL};
 assert(result(&s)==MISSING);s.present=1;assert(result(&s)==REG_ERROR);s.registered=1;assert(result(&s)==NO_DATA);
 add(&s,8,1,104,1000000001LL,1);assert(s.foreign==1&&!s.n);
 add(&s,7,9,104,1000000001LL,1);assert(s.foreign==2&&!s.n&&result(&s)==INVALID_DATA);s.foreign=0;
 add(&s,7,1,104,800000000LL,1);assert(s.stale==1&&!s.n);
 add(&s,7,1,104,1000000001LL,NAN);assert(result(&s)==INVALID_DATA);s.invalid=0;
 add(&s,7,1,104,1500000001LL,1);assert(result(&s)==SHORT_STREAM);
 add(&s,7,1,104,1400000001LL,1);assert(result(&s)==INVALID_DATA);s.badorder=0;
 for(int i=0;i<9;i++)add(&s,7,1,104,1600000000LL+100000000LL*i,1);assert(result(&s)==NO_STIMULUS);
 add(&s,7,1,104,2800000000LL,2);assert(result(&s)==VERIFIED);s.ioerror=1;assert(result(&s)==STREAM_ERROR);
 s=(struct stream){.type=8,.handle=8,.dims=1,.start=1,.present=1,.registered=1};add(&s,8,8,104,2000000000LL,0);assert(result(&s)==NO_STIMULUS);
 add(&s,8,8,104,2600000000LL,5);assert(result(&s)==VERIFIED);add(&s,8,8,104,2700000000LL,-1);assert(result(&s)==INVALID_DATA);
 s=(struct stream){.type=8,.handle=8,.dims=1,.start=1,.present=1,.registered=1};
 add(&s,8,8,104,2400000000LL,5);add(&s,8,8,104,2600000000LL,4.9f);assert(result(&s)==NO_STIMULUS);
 add(&s,8,8,104,2800000000LL,0);assert(result(&s)==VERIFIED);
 s=(struct stream){.type=6,.handle=8,.dims=1,.start=1,.present=1,.registered=1};add(&s,8,6,104,2000000000LL,1000);add(&s,8,6,104,2900000000LL,1000);assert(result(&s)==VERIFIED);
 add(&s,8,6,100,3000000000LL,1000);assert(result(&s)==INVALID_DATA);
 s=(struct stream){.type=5,.handle=51,.dims=1,.start=1,.present=1,.registered=1};
 add(&s,51,5,104,2000000000LL,20);add(&s,51,5,104,2200000000LL,1);
 assert(result(&s)==NO_STIMULUS);add(&s,51,5,104,2400000000LL,18);
 assert(result(&s)==VERIFIED&&s.rises==1&&s.falls==1);
 s=(struct stream){.type=5,.handle=51,.dims=1,.start=1,.present=1,.registered=1};
 add(&s,51,5,104,2000000000LL,20);add(&s,51,5,104,2200000000LL,19.9f);add(&s,51,5,104,2400000000LL,20.1f);
 assert(result(&s)==NO_STIMULUS);
 s=(struct stream){.type=11,.handle=0x800a,.dims=4,.start=1,.present=1,.registered=1};
 float q[6]={0,0,0,0,0,0};observe(&s,s.handle,s.type,104,104,1500000000LL,3000000000LL,q);
 assert(result(&s)==INVALID_DATA);
 s=(struct stream){.type=11,.handle=0x800a,.dims=4,.start=1,.present=1,.registered=1};
 for(int i=0;i<9;i++){float r[6]={i*0.02f,0,0,sqrtf(1.0f-i*0.02f*i*0.02f),0,0};observe(&s,s.handle,s.type,104,104,1600000000LL+100000000LL*i,3000000000LL,r);}
 assert(result(&s)==VERIFIED);
 puts("Synthetic fixture only: rejected missing, registration-only, ghost/wrong type, wrong handle, stale, invalid sizes, NaN, backstep, short/unchanged streams; accepted changing prox and constant positive pressure.");
}
