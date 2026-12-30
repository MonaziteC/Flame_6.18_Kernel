/* SPDX-License-Identifier: Apache-2.0 */
#define HOST_TEST 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "flame_early_decisions.h"
#include "ssc_suid_query.h"
static unsigned n;
static void test(bool ok,const char *why){if(!ok){fprintf(stderr,"FAIL %s\n",why);exit(1);}printf("PASS %s\n",why);++n;}
int main(void){
 struct flame_phase p={.paired=true,.seed=true,.released_zero=true};
 test(flame_phase_allowed(p,false),"early verified seed/pair/release0");
 test(!flame_phase_allowed(p,true),"late without safe skip/boot done denied");
 p.seed=false;test(!flame_phase_allowed(p,false),"no seed early denied");
 test(flame_can_record_skip(p,false,true,true),"positive manual offline no-attempt skip");
 test(!flame_can_record_skip(p,false,false,true),"wrong marker no skip");
 p.attempted=true;test(!flame_can_record_skip(p,false,true,true),"unknown attempted cannot mark skip");
 p.boot_done=true;p.released_zero=false;p.released_one=true;p.safe_skip=true;p.early_stopped=true;
 test(!flame_phase_allowed(p,true),"attempted or D-state never late retry");
 p.attempted=false;p.safe_skip=false;test(!flame_phase_allowed(p,true),"absent positive skip never late");
 p.safe_skip=true;p.early_stopped=false;test(!flame_phase_allowed(p,true),"early still running cannot late");
 p.early_stopped=true;test(flame_phase_allowed(p,true),"safe skip+stopped+unattempted baseline only");
 p.boot_ok=true;test(!flame_phase_allowed(p,true),"already boot OK cannot add ref");
 p.boot_ok=false;p.seed=true;p.boot_done=false;test(!flame_phase_allowed(p,false),"HAL released no late early worker");
 test(!strcmp(flame_finish_target(true,true,true,true,true),"vendor.flame-ssc-wait"),"all true stops completed waiter only");
 test(!strcmp(flame_finish_target(false,true,true,true,true),"vendor.sensors"),"registry failure stop private listener");
 test(!strcmp(flame_finish_target(true,false,true,true,true),"vendor.sensors"),"accel failure stop private listener");
 test(!strcmp(flame_finish_target(true,true,false,true,true),"vendor.sensors"),"seed/SLPI/release changed stop private listener");
 test(!strcmp(flame_finish_target(true,true,true,false,true),"vendor.sensors"),"registered lost stop private listener");
 test(!strcmp(flame_finish_target(true,true,true,true,false),"vendor.sensors"),"stale registered but dead service stop listener");
 test(flame_lookup_retry(0,1,true,true),"empty retry once");
 test(!flame_lookup_retry(-1,1,true,true),"protocol/permission no retry");
 test(!flame_lookup_retry(0,2,true,true),"two attempts maximum");
 test(!flame_lookup_retry(0,1,false,true),"state changed no retry");
 test(!flame_lookup_retry(0,1,true,false),"deadline no retry");
 test(flame_fw_meta(true,0,0,0644,8380,8380,true),"actual firmware root 0644 exact RO size");
 test(!flame_fw_meta(true,0,0,0644,8381,8380,true),"wrong firmware length denied");
 test(!flame_fw_meta(false,0,0,0644,8380,8380,true),"nonregular firmware denied");
 test(!flame_fw_meta(true,1000,0,0644,8380,8380,true),"wrong owner denied");
 test(!flame_fw_meta(true,0,0,0664,8380,8380,true),"wider mode denied");
 test(!flame_fw_meta(true,0,0,0644,8380,8380,false),"RW mount denied");
 const uint8_t accel[]={0x0a,0x12,0x09,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0x11,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0x15,0x00,0x02,0x00,0x00,0x1a,0x04,0x08,0x01,0x10,0x01,0x22,0x0d,0x12,0x0b,0x0a,0x05,'a','c','c','e','l',0x10,0x00,0x18,0x01};
 const uint8_t registry[]={0x0a,0x12,0x09,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0x11,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0x15,0x00,0x02,0x00,0x00,0x1a,0x04,0x08,0x01,0x10,0x01,0x22,0x10,0x12,0x0e,0x0a,0x08,'r','e','g','i','s','t','r','y',0x10,0x00,0x18,0x00};
 struct sq_buf b=sq_request(true);test(!b.bad&&b.n==sizeof accel&&!memcmp(b.b,accel,b.n),"official wire accel default no subscription");
 b=sq_request(false);test(!b.bad&&b.n==sizeof registry&&!memcmp(b.b,registry,b.n),"registry nondefault no subscription");
 const uint8_t event[]={0x0a,5,'a','c','c','e','l',0x12,18,9,1,0,0,0,0,0,0,0,17,2,0,0,0,0,0,0,0};
 test(sq_suid_event((struct sq_slice){event,sizeof event},true)==1,"real-shape nonzero UID fixture");
 test(sq_suid_event((struct sq_slice){event,7},true)==0,"shape valid empty returns retry not ready");
 test(sq_suid_event((struct sq_slice){event,sizeof event-1},true)<0,"truncation fatal");
 test(sq_suid_event((struct sq_slice){event,sizeof event},false)<0,"wrong datatype fatal");
 uint8_t two[sizeof event+20];memcpy(two,event,sizeof event);memcpy(two+sizeof event,event+7,20);two[sizeof event+3]=3;
 test(sq_suid_event((struct sq_slice){two,sizeof two},true)<0,"ambiguous default accel fatal");
 const uint8_t response[]={2,4,0,0,0,0,0,0x10,8,0,4,0,0,0,0,0,0,0};
 struct sq_result r;test(!sq_response((struct sq_slice){response,sizeof response},&r)&&r.client==4,"QMI ACK+client required");
 test(sq_response((struct sq_slice){response,7},&r)<0,"ACK alone cannot qualify");
 const uint8_t report[]={1,8,0,7,0,0,0,0,0,0,0,2,2,0,0,0};
 test(sq_report((struct sq_slice){report,sizeof report},4,true)<0,"wrong client fails");
 printf("HOST ONLY %u tests; no actual DSP/request executed\n",n);return 0;
}

