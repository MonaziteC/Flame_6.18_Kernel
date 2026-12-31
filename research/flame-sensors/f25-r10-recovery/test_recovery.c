/* SPDX-License-Identifier: BSD-3-Clause */
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include <linux/qrtr.h>
#include <sys/socket.h>
#include "flame_ssc_recovery_contract.h"
#define PROP_VALUE_MAX 92
#define TAG "fixture"
#define ANDROID_LOG_INFO 4
#define ANDROID_LOG_WARN 5
#define ANDROID_LOG_ERROR 6
#define LOOKUP_MS 1500
#define SLPI_BASE "fake/"
#define SEED_PROP "vendor.flame.sensor.registry_ready"
#define SSC_READY_PROP "vendor.flame.sensor.ssc_ready"
#define HAL_RELEASE_PROP "vendor.flame.sensor.first_hal_released"
#define LISTENER_PROP "vendor.flame.sensor.listener_registered"

struct ctx {int sysfs;struct sockaddr_qrtr endpoint;};
struct property {char key[96],value[96];} p[64];static unsigned np;
static int64_t tick;
static uint32_t phys_epoch,epnode;
static bool physical,epoch_available,inventory_ok,change_after_inventory,malformed,attach_failure,attach_race;
static unsigned retires,attaches,ready,inventory_calls;
static bool delayed_running;
static const char *get(const char *key){
 for(unsigned i=0;i<np;i++)if(!strcmp(p[i].key,key))return p[i].value;
 return "";
}
static void set(const char*key,const char*value){
 for(unsigned i=0;i<np;i++)if(!strcmp(p[i].key,key)){
  snprintf(p[i].value,sizeof p[i].value,"%s",value);return;
 }
 assert(np<64);snprintf(p[np].key,sizeof p[np].key,"%s",key);
 snprintf(p[np++].value,96,"%s",value);
}
static int __system_property_get(const char *k,char *out){strcpy(out,get(k));return (int)strlen(out);}
static void attached(void){
 const char*e=get("vendor.flame.sensor.recovery_epoch");
 set("vendor.flame.sensor.listener_epoch",e);
 set("vendor.flame.sensor.listener_registered","1");
 set("vendor.flame.sensor.rpc_failed","0");
 set("init.svc.vendor.sensors","running");
}
static int __system_property_set(const char*k,const char*v){
 set(k,v);
 if(!strcmp(k,"vendor.flame.sensor.recovery_phase")){
  if(!strcmp(v,"retire")){
   retires++;set("init.svc.vendor.sensors","stopped");
   /* Old ACK may be stale because init killed old AP process. */
  }else if(!strcmp(v,"attach")){
   attaches++;assert(!strcmp(get("init.svc.vendor.sensors"),"stopped"));
   set("vendor.flame.sensor.listener_attempt_epoch",get("vendor.flame.sensor.recovery_epoch"));
   set("vendor.flame.sensor.listener_registered","0");
   if(attach_failure){}else if(attach_race)delayed_running=true;else attached();
  }else if(!strcmp(v,"ready"))ready++;
 }
 return 0;
}
static int __android_log_print(int level,const char*tag,const char*fmt,...){(void)level;(void)tag;(void)fmt;return 0;}
static int sys_leaf(int fd,const char*path,char*out,size_t z,void*st){
 (void)fd;(void)path;(void)st;if(!epoch_available)return -1;
 snprintf(out,z,"%u",phys_epoch);return 0;
}
static bool paired(void){return true;}
static bool prop_is(const char*k,const char*v){return !strcmp(get(k),v);}
static int state(struct ctx*c){(void)c;return physical?1:0;}
static int64_t monotonic_ms(void *unused){(void)unused;return tick;}
static int pause_ms(void*u,unsigned ms){(void)u;tick+=ms;if(delayed_running){attached();delayed_running=false;}return 0;}
static int lookup(struct ctx*c,int64_t limit){
 assert(tick<limit);
 if(malformed)return -1;
 c->endpoint=(struct sockaddr_qrtr){AF_QIPCRTR,epnode,7};tick+=2;return physical?1:0;
}
int flame_inventory_ready(uint32_t epoch,int64_t deadline){
 inventory_calls++;assert(tick<deadline&&epoch==phys_epoch);
 if(change_after_inventory)epnode++;
 return inventory_ok?1:0;
}
#include "recovery_gate.inc"
static void setup(uint32_t epoch,bool running,bool stopped,bool ack){
 np=0;tick=0;phys_epoch=epoch;epnode=5;physical=true;epoch_available=true;inventory_ok=true;
 change_after_inventory=malformed=attach_failure=attach_race=delayed_running=false;
 retires=attaches=ready=inventory_calls=0;
 set(SEED_PROP,"1");set(SSC_READY_PROP,"1");set(HAL_RELEASE_PROP,"1");
 set(RP_FIRST_STARTED,"1");set(RP_ARM,"1");set(HAL_SVC,"stopped");set("sys.boot_completed","1");
 set(RP_PHASE,"idle");set(RP_BOOT_EPOCH,"18");set(RP_LISTENER_EPOCH,"18");
 set(LISTENER_PROP,ack?"1":"0");set(LISTENER_SVC,running?"running":stopped?"stopped":"restarting");
}
static void pure_checks(void){
 const char*bad[]={"00","01","+1","-1"," 1","1 ","4294967296","999999999999999999","1x","0\n"};
 for(unsigned i=0;i<sizeof bad/sizeof bad[0];i++)assert(flame_parse_epoch(bad[i]).state==FLAME_EPOCH_INVALID);
 assert(flame_parse_epoch("").state==FLAME_EPOCH_ABSENT&&flame_parse_epoch("0").value==0&&flame_parse_epoch("4294967295").value==UINT32_MAX);
 struct flame_recovery_view v={.paired_registry_ssc=true,.initial_hal_released=true,.init_recovery_armed=true,
  .gate_attach=true,.ack_cleared=true,.boot_epoch=flame_parse_epoch("18"),
  .old_listener_epoch=flame_parse_epoch("18"),.desired_epoch=flame_parse_epoch("19"),.attempt_epoch=flame_parse_epoch("")};
 assert(flame_recovery_entry(&v));
 v.attempt_epoch=flame_parse_epoch("19");assert(!flame_recovery_entry(&v));assert(flame_recovery_finish(&v,19));
 assert(!flame_recovery_finish(&v,20));v.ack_cleared=false;assert(!flame_recovery_finish(&v,19));v.ack_cleared=true;
 v.gate_attach=false;assert(!flame_recovery_finish(&v,19));v.gate_attach=true;
 v.desired_epoch=flame_parse_epoch("18");assert(!flame_recovery_generation(&v));
 v.desired_epoch=flame_parse_epoch("20");assert(!flame_recovery_generation(&v));
 v.boot_epoch=v.old_listener_epoch=flame_parse_epoch("4294967295");v.desired_epoch=flame_parse_epoch("0");assert(!flame_recovery_generation(&v));
}
static void run(const char*name,int expect,unsigned retire,unsigned attach,unsigned proof){
 struct ctx c={.sysfs=4};
 int rc=rp_runtime(&c);
 assert(rc==expect&&retires==retire&&attaches==attach&&inventory_calls==proof&&ready==(expect==0));
 assert(tick<=70000);
 printf("PASS %s epoch=%u phase=%s tick=%lld retire=%u attach=%u proof=%u\n",name,phys_epoch,get(RP_PHASE),(long long)tick,retires,attaches,inventory_calls);
}
int main(void){
 pure_checks();
 setup(18,true,false,true);run("reuse actual same epoch",0,0,0,1);
 setup(19,true,false,true);run("retire old then one attach",0,1,1,1);
 setup(19,false,true,true);run("stale ACK but actual old stopped",0,0,1,1);
 setup(19,false,true,true);attach_race=true;run("init child running-property race",0,0,1,1);
 setup(18,false,true,false);run("same epoch dead listener never attach",1,0,0,0);
 setup(20,true,false,true);run("multiple crashes never attach",1,0,0,0);
 setup(19,false,true,true);physical=false;run("no real physical ready",1,0,0,0);
 setup(19,false,true,true);malformed=true;run("malformed QRTR",1,0,0,0);
 setup(19,false,true,true);attach_failure=true;run("failed attach no retry",1,0,1,0);
 setup(18,true,false,true);inventory_ok=false;run("no actual inventory",1,0,0,1);
 setup(19,false,true,true);change_after_inventory=true;run("endpoint changed after proof",1,0,1,1);
 setup(18,true,false,true);set(RP_BOOT_EPOCH,"");run("no recorded cold epoch",1,0,0,0);
 setup(18,true,false,true);set(RP_PHASE,"ready");run("no repeated authorized recovery",1,0,0,0);
 setup(18,true,false,true);set("sys.boot_completed","0");run("no pre-desktop recovery",1,0,0,0);
 struct ctx c={.sysfs=4};
 setup(18,true,false,true);set(RP_BOOT_EPOCH,"");set(RP_PHASE,"");set(HAL_RELEASE_PROP,"0");
 rp_record_cold_epoch(&c);assert(!strcmp(get(RP_BOOT_EPOCH),"18")&&!*get(RP_PHASE));
 rp_confirm_cold_epoch(&c);assert(!strcmp(get(RP_PHASE),"idle"));
 setup(18,true,false,true);set(RP_BOOT_EPOCH,"");set(RP_PHASE,"");set(HAL_RELEASE_PROP,"0");
 rp_record_cold_epoch(&c);phys_epoch=19;rp_confirm_cold_epoch(&c);assert(!*get(RP_PHASE));
 setup(18,true,false,true);set(RP_PHASE,"");set(HAL_RELEASE_PROP,"0");set(LISTENER_PROP,"0");
 rp_confirm_cold_epoch(&c);assert(!*get(RP_PHASE));
 setup(18,true,false,true);set(RP_BOOT_EPOCH,"");set(RP_PHASE,"");epoch_available=false;
 rp_record_cold_epoch(&c);assert(!*get(RP_BOOT_EPOCH)&&!*get(RP_PHASE));
 puts("PASS pure epoch parsing, optional cold snapshot and postregistration epoch confirmation; startup crash or absent ACK never arms recovery");
}
