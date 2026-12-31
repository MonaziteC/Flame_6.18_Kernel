/* SPDX-License-Identifier: GPL-2.0-only */
#include "enc_hfi4_contract.h"
#include <assert.h>
#include <stdio.h>
static unsigned checks;
#define C(x) do{assert(x);checks++;}while(0)
static void put(uint8_t*p,size_t word,uint32_t n){p+=4*word;p[0]=(uint8_t)n;p[1]=(uint8_t)(n>>8);p[2]=(uint8_t)(n>>16);p[3]=(uint8_t)(n>>24);}
static void req(uint8_t*p,uint32_t type,uint32_t size,uint32_t min,uint32_t host,uint32_t count,uint32_t align){
 put(p,0,type);put(p,1,size);put(p,2,0);put(p,3,min);put(p,4,host);put(p,5,count);put(p,6,1);put(p,7,align);
}
int main(void){
 struct eh4_snapshot s; uint64_t total; uint8_t r[EH4_REQ_BYTES*5]={0},bad[sizeof(r)];
 req(r,1,307200,2,3,4,128);req(r+32,2,65536,1,2,3,4096);req(r+64,4,4000,1,1,2,4096);req(r+96,6,5000,1,1,1,8192);req(r+128,9,0,2,2,4,0);
 C(eh4_parse_snapshot(&s,r,sizeof(r),1)); C(s.req[1].min==2&&s.req[1].min_host==3);C(eh4_has(&s,9));
 C(eh4_trial_accept(&s,4,307200,3,65536,&total)&&total==16384);C(!eh4_trial_accept(&s,3,307200,3,65536,&total)&&!total);C(!eh4_trial_accept(&s,4,307199,3,65536,&total));C(!eh4_trial_accept(&s,4,307200,2,65536,&total));C(!eh4_trial_accept(&s,4,307200,3,65535,&total));
 C(!eh4_trial_accept(&s,4,128u*1024u*1024u,3,65536,&total));C(!eh4_trial_accept(&s,0xffffffffu,0xffffffffu,3,65536,&total));
 C(!eh4_parse_snapshot(&s,r,sizeof(r),0)&&!s.present);C(!eh4_parse_snapshot(&s,NULL,sizeof(r),1));C(!eh4_parse_snapshot(&s,r,0,1));C(!eh4_parse_snapshot(NULL,r,sizeof(r),1));
 for(size_t n=1;n<sizeof(r);n++) if(n%32) C(!eh4_parse_snapshot(&s,r,n,1)&&!s.present);
 memcpy(bad,r,sizeof(r));put(bad,0,0);C(!eh4_parse_snapshot(&s,bad,sizeof(bad),1));put(bad,0,13);C(!eh4_parse_snapshot(&s,bad,sizeof(bad),1));put(bad,0,2);C(!eh4_parse_snapshot(&s,bad,sizeof(bad),1));
 memcpy(bad,r,sizeof(r));put(bad+64,5,0);C(eh4_parse_snapshot(&s,bad,sizeof(bad),1));C(!eh4_trial_accept(&s,4,307200,3,65536,&total));
 memcpy(bad,r,sizeof(r));put(bad+64,7,123);C(eh4_parse_snapshot(&s,bad,sizeof(bad),1));C(!eh4_trial_accept(&s,4,307200,3,65536,&total));
 memcpy(bad,r,sizeof(r));put(bad+64,1,128u*1024u*1024u);C(eh4_parse_snapshot(&s,bad,sizeof(bad),1));C(!eh4_trial_accept(&s,4,307200,3,65536,&total));
 memcpy(bad,r,sizeof(r));put(bad+64,0,10);C(eh4_parse_snapshot(&s,bad,sizeof(bad),1));C(!eh4_trial_accept(&s,4,307200,3,65536,&total));
 C(eh4_parse_snapshot(&s,r,64,1));C(!eh4_trial_accept(&s,4,307200,3,65536,&total));
 struct eh4_expected_fbd e={.session=0x1234,.address=0x16400000,.output_tag=5,.capacity=65536,.encoder_session=1,.queued=1};
 struct eh4_fbd f; uint8_t p[EH4_FBD_BYTES]={0},q[EH4_FBD_BYTES];
 put(p,0,sizeof(p));put(p,1,EH4_FBD_MSG);put(p,2,e.session);put(p,3,1);put(p,4,123);put(p,6,EH4_SYNCFRAME|EH4_ENDOFFRAME);put(p,10,32);put(p,11,65536);put(p,12,8192);put(p,13,17);put(p,14,e.output_tag);put(p,15,1);put(p,16,e.address);
 C(eh4_parse_fbd(&f,p,sizeof(p),&e)&&f.offset==32&&f.length==8192&&f.input_tag==17&&f.timestamp==((1ull<<32)|123));
 for(size_t n=0;n<sizeof(p);n++){C(!eh4_parse_fbd(&f,p,n,&e)&&!f.length);}
 C(!eh4_parse_fbd(&f,p,104,&e));
 e.encoder_session=0;C(!eh4_parse_fbd(&f,p,sizeof(p),&e));e.encoder_session=1;e.queued=0;C(!eh4_parse_fbd(&f,p,sizeof(p),&e));e.queued=1;
 #define REJECT(w,v) do{memcpy(q,p,sizeof(q));put(q,w,v);C(!eh4_parse_fbd(&f,q,sizeof(q),&e)&&!f.length);}while(0)
 REJECT(0,72);REJECT(1,0x221007);REJECT(2,0x1235);REJECT(5,1);REJECT(6,EH4_CORRUPT);REJECT(6,EH4_DROP_FRAME);REJECT(6,EH4_EXTRADATA);REJECT(10,65537);REJECT(11,0);REJECT(11,65537);REJECT(12,65505);REJECT(12,0);REJECT(14,6);REJECT(16,e.address+4096);REJECT(17,0x1000);
 memcpy(q,p,sizeof(q));put(q,6,EH4_EOS);put(q,12,0);C(eh4_parse_fbd(&f,q,sizeof(q),&e)&&!f.length);
 put(q,6,EH4_EOS|EH4_CODECCONFIG);C(!eh4_parse_fbd(&f,q,sizeof(q),&e));put(q,12,32);C(eh4_parse_fbd(&f,q,sizeof(q),&e)&&f.length==32);
 printf("PASS HFI4 encoder host contract: %u synthetic checks; no hardware claims\n",checks);return 0;
}
