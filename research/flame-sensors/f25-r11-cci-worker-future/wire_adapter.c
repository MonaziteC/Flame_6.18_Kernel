/* SPDX-License-Identifier: Apache-2.0
 * Reuse exact reviewed R10 parser; accept actual CCI raw QMI TLVs (not a
 * synthesized QMI result/header). One true client ID and actual SUID set.
 */
#define _GNU_SOURCE
#include "wire_adapter.h"
#define SQ_FIXTURE
#include "inventory_contract.h"
#undef SQ_FIXTURE
#include <stdlib.h>
struct flame_cci_wire {struct ri_set s;};
struct flame_cci_wire *flame_cci_wire_new(void){return calloc(1,sizeof(struct flame_cci_wire));}
void flame_cci_wire_free(struct flame_cci_wire*w){free(w);}
bool flame_cci_valid_query_name(const char*s,size_t cap){return s&&ri_name(s,strnlen(s,cap));}
bool flame_cci_valid_uid(struct flame_suid u){return (u.lo||u.hi)&&!(u.lo==SQ_LOOKUP&&u.hi==SQ_LOOKUP);}
bool flame_cci_make_suid_request(const char*name,uint8_t*out,size_t cap,size_t*n){
    if(!out||!n||!flame_cci_valid_query_name(name,64)||cap<5)return false;
    struct sq_buf b=ri_suid_request(name,false);
    if(b.bad||b.n>cap-5||b.n>UINT16_MAX-2)return false;
    out[0]=1;sq_w16(out+1,b.n+2);sq_w16(out+3,b.n);
    memcpy(out+5,b.b,b.n);*n=b.n+5;return true;
}
static bool cid_match(struct ri_set*s,uint64_t cid){
    if(s->cid_seen&&s->cid!=cid)return false;
    s->cid_seen=true;s->cid=cid;return true;
}
bool flame_cci_feed_ack(struct flame_cci_wire*w,const uint8_t*b,size_t n){
    if(!w)return false;
    struct ri_set*s=&w->s;
    struct sq_result a;
    if(s->fault||s->ack||!b||!n||n>65535||
       sq_response((struct sq_slice){b,n},&a)||a.result||a.error||!a.client_present||
       (a.sns_present&&a.sns)||!cid_match(s,a.client)){
        if(!s->fault)s->fault=SQ_PROTOCOL;
        return false;
    }
    s->ack=true;return true;
}
bool flame_cci_feed_indication(struct flame_cci_wire*w,const char*name,const uint8_t*b,size_t n){
    if(!w)return false;
    struct ri_set*s=&w->s;uint64_t cid=0;
    if(s->fault||!b||!n||n>65535||!flame_cci_valid_query_name(name,64)||
       ri_suid_ind((struct sq_slice){b,n},name,s,&cid)||!cid_match(s,cid)){
        if(!s->fault)s->fault=SQ_PROTOCOL;
        return false;
    }
    return true;
}
struct flame_cci_wire_state flame_cci_status(const struct flame_cci_wire*w,struct flame_suid uid){
    if(!w)return (struct flame_cci_wire_state){.fault=true};
    const struct ri_set*s=&w->s;
    struct flame_cci_wire_state r={.ack=s->ack,.seen=s->seen,.fault=s->fault!=0,.count=s->count};
    if(ri_set_ready(s,1))for(unsigned i=0;i<s->count;i++)
        if(s->uid[i].lo==uid.lo&&s->uid[i].hi==uid.hi)r.present=true;
    return r;
}
