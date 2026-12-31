/* SPDX-License-Identifier: Apache-2.0
 * Runtime recovery only; included by the existing Flame gate after its
 * physical state/QRTR functions. All actual inventory is delegated to the
 * independent read-only probe. Never writes remoteproc, persist or HAL data.
 */
#include "flame_ssc_recovery_contract.h"
#include "inventory_probe.h"
#define RP_BASE "vendor.flame.sensor."
#define RP_BOOT_EPOCH RP_BASE "boot_epoch"
#define RP_LISTENER_EPOCH RP_BASE "listener_epoch"
#define RP_ATTEMPT_EPOCH RP_BASE "listener_attempt_epoch"
#define RP_EPOCH RP_BASE "recovery_epoch"
#define RP_PHASE RP_BASE "recovery_phase"
#define RP_ARM RP_BASE "recovery_attempted"
#define RP_FIRST_STARTED RP_BASE "first_hal_started"
#define RP_RPC_FAILED RP_BASE "rpc_failed"
#define SLPI_CRASH_COUNT SLPI_BASE "flame_slpi_crash_count"
#define HAL_SVC "init.svc.vendor.sensors-hal-2-0-multihal"
#define LISTENER_SVC "init.svc.vendor.sensors"

static struct flame_epoch rp_prop_epoch(const char *key) {
 char b[PROP_VALUE_MAX]={0};int n=__system_property_get(key,b);
 if(n<0||(size_t)n>=sizeof b||b[n])return (struct flame_epoch){FLAME_EPOCH_INVALID,0};
 if(!n)return (struct flame_epoch){FLAME_EPOCH_ABSENT,0};
 return flame_parse_epoch(b);
}
static int rp_set_epoch(const char *key,uint32_t epoch) {
 char b[16];int n=snprintf(b,sizeof b,"%u",epoch);
 if(n<1||(size_t)n>=sizeof b)return -1;
 return __system_property_set(key,b);
}
static struct flame_epoch rp_kernel_epoch(struct ctx*c) {
 char b[32];
 if(sys_leaf(c->sysfs,SLPI_CRASH_COUNT,b,sizeof b,NULL))
  return (struct flame_epoch){FLAME_EPOCH_INVALID,0};
 return flame_parse_epoch(b);
}
/* Called only on the proven cold path immediately before its original
 * ssc_ready publication. Epoch support is OPTIONAL here: absence/failure
 * cannot turn R7's real first-boot success into a failure. */
static void rp_record_cold_epoch(struct ctx*c) {
 struct flame_epoch a=rp_kernel_epoch(c);
 if(a.state==FLAME_EPOCH_VALID&&state(c)==1){
  struct flame_epoch b=rp_kernel_epoch(c);
  if(flame_epoch_eq(a,b)&&!rp_set_epoch(RP_BOOT_EPOCH,a.value)){
   __android_log_print(ANDROID_LOG_INFO,TAG,"SLPI initial epoch snapshot=%u (listener not yet confirmed)",a.value);
   return;
  }
 }
 __android_log_print(ANDROID_LOG_WARN,TAG,"No stable cold epoch; first release unchanged, runtime recovery not armed");
}
/* The initial epoch is taken before listener method0. Arm runtime
 * recovery only when the original successful waiter has observed its real
 * ACK, genuine SUIDs, and the very same physical epoch after registration.
 * A startup crash or unavailable observer cannot authorize later retirement
 * of a possibly current listener. Cold HAL release remains unchanged. */
static void rp_confirm_cold_epoch(struct ctx*c) {
 struct flame_epoch boot=rp_prop_epoch(RP_BOOT_EPOCH);
 struct flame_epoch listener=rp_prop_epoch(RP_LISTENER_EPOCH);
 struct flame_epoch a=rp_kernel_epoch(c);
 if(flame_epoch_eq(boot,listener)&&flame_epoch_eq(boot,a)&&
    prop_is(HAL_RELEASE_PROP,"0")&&prop_is(LISTENER_SVC,"running")&&
    prop_is(LISTENER_PROP,"1")&&state(c)==1&&
    flame_epoch_eq(a,rp_kernel_epoch(c))&&
    !__system_property_set(RP_PHASE,"idle")){
  __android_log_print(ANDROID_LOG_INFO,TAG,"SLPI actual cold registration confirmed epoch=%u",a.value);
  return;
 }
 __android_log_print(ANDROID_LOG_WARN,TAG,"Cold listener epoch not confirmed after real discovery; normal HAL release unchanged, runtime recovery not armed");
}
static bool rp_prerequisites(void) {
 return paired()&&prop_is(SEED_PROP,"1")&&prop_is(SSC_READY_PROP,"1")&&
  prop_is(HAL_RELEASE_PROP,"1")&&prop_is(RP_FIRST_STARTED,"1")&&
  prop_is(RP_ARM,"1")&&prop_is(HAL_SVC,"stopped")&&prop_is("sys.boot_completed","1");
}
static int rp_phase(const char *s) {
 if(__system_property_set(RP_PHASE,s))return -1;
 __android_log_print(ANDROID_LOG_INFO,TAG,"SSC recovery phase=%s",s);return 0;
}
static bool rp_same_endpoint(struct sockaddr_qrtr a,struct sockaddr_qrtr b){
 return a.sq_family==AF_QIPCRTR&&a.sq_family==b.sq_family&&
        a.sq_node==b.sq_node&&a.sq_port==b.sq_port;
}
/* 1 physical current proof, 0 still rebuilding, -1 malformed/forbidden.
 * Numeric QRTR node/port may be reused after SSR: the kernel crash count
 * is checked independently before and after the actual lookup. */
static int rp_physical(struct ctx*c,struct flame_epoch *epoch,int64_t end) {
 if(!rp_prerequisites())return -1;
 struct flame_epoch a=rp_kernel_epoch(c);
 if(a.state!=FLAME_EPOCH_VALID)return -1;
 /* The normal state() treats crashed as a startup refusal; here wait for
  * the real kernel's own recovery, NOT a command to restart the SLPI. */
 if(state(c)!=1)return 0;
 int64_t now=monotonic_ms(NULL);if(now<0||now>=end)return -1;
 int64_t limit=now+LOOKUP_MS;if(limit>end)limit=end;
 int r=lookup(c,limit);if(r!=1)return r;
 if(state(c)!=1)return 0;
 struct flame_epoch b=rp_kernel_epoch(c);
 if(!flame_epoch_eq(a,b))return 0;
 *epoch=a;return 1;
}
static bool rp_link_current(struct ctx*c,struct flame_epoch target,
                            struct sockaddr_qrtr ep,int64_t end){
 struct flame_epoch now={FLAME_EPOCH_INVALID,0};
 return rp_physical(c,&now,end)==1&&flame_epoch_eq(target,now)&&
        rp_same_endpoint(ep,c->endpoint);
}
static bool rp_listener_current(struct flame_epoch e,bool reattached){
 if(!prop_is(LISTENER_SVC,"running")||!prop_is(LISTENER_PROP,"1")||
    !flame_epoch_eq(e,rp_prop_epoch(RP_LISTENER_EPOCH)))return false;
 if(!reattached)return rp_prop_epoch(RP_ATTEMPT_EPOCH).state==FLAME_EPOCH_ABSENT;
 return flame_epoch_eq(e,rp_prop_epoch(RP_ATTEMPT_EPOCH))&&
        prop_is(RP_RPC_FAILED,"0");
}
static int rp_runtime(struct ctx*c){
 if(!rp_prerequisites()||!prop_is(RP_PHASE,"idle")){
  __android_log_print(ANDROID_LOG_ERROR,TAG,"SSC runtime recovery refused (init/boot/phase)");
  return 1;
 }
 if(rp_phase("armed"))return 1;
 const char *why="baseline/epoch";bool reattached=false;
 struct flame_epoch boot=rp_prop_epoch(RP_BOOT_EPOCH),old=rp_prop_epoch(RP_LISTENER_EPOCH);
 if(!flame_epoch_eq(boot,old)||boot.value==UINT32_MAX||
    rp_prop_epoch(RP_ATTEMPT_EPOCH).state!=FLAME_EPOCH_ABSENT)goto fail;
 int64_t start=monotonic_ms(NULL);if(start<0)goto fail;
 int64_t end=start+70000,phys_end=start+14000;
 struct flame_epoch current={FLAME_EPOCH_INVALID,0};
 enum flame_recovery_route route=FLAME_RECOVERY_REFUSE;
 why="current physical SSC generation";
 for(;;){
  int64_t t=monotonic_ms(NULL);if(t<0||t>=phys_end)goto fail;
  int r=rp_physical(c,&current,phys_end);if(r<0)goto fail;
  if(r==1){
   if(current.value<boot.value||current.value>boot.value+1u)goto fail;
   route=flame_recovery_route(boot,old,current,true,
       prop_is(LISTENER_SVC,"running"),prop_is(LISTENER_SVC,"stopped"),
       prop_is(LISTENER_PROP,"1"));
   if(route!=FLAME_RECOVERY_REFUSE)break;
   /* Same epoch with stopped/stale listener is not permission for a new
    * registration. Wait for evidence of actual later kernel epoch. */
  }
  if(pause_ms(NULL,200))goto fail;
 }
 struct sockaddr_qrtr ep=c->endpoint;
 if(rp_set_epoch(RP_EPOCH,current.value))goto fail;
 if(route==FLAME_RECOVERY_REUSE){
  why="reuse actual same-epoch listener";
  if(rp_phase("reuse")||!rp_listener_current(current,false))goto fail;
 }else{
  reattached=true;
  if(route==FLAME_RECOVERY_RETIRE){
   /* Only for observed later kernel epoch; old AP listener is now stale.
    * Init serializes the single stop. No remoteproc or hardware control. */
   why="retire stale AP listener";
   if(rp_phase("retire"))goto fail;
   int64_t stop_end=monotonic_ms(NULL);
   if(stop_end<0)goto fail;
   stop_end+=6000;if(stop_end>end)stop_end=end;
   while(!prop_is(LISTENER_SVC,"stopped")){
    int64_t t=monotonic_ms(NULL);if(t<0||t>=stop_end||!rp_prerequisites()||pause_ms(NULL,100))goto fail;
   }
  }
  why="new epoch endpoint before attach";
  if(!prop_is(LISTENER_SVC,"stopped")||!rp_link_current(c,current,ep,end)||
     !flame_epoch_eq(old,rp_prop_epoch(RP_LISTENER_EPOCH))||
     rp_prop_epoch(RP_ATTEMPT_EPOCH).state!=FLAME_EPOCH_ABSENT)goto fail;
  /* The existing listener native attach+register executes once in init.
   * Its ACK/epoch can only be published after method0 + real eventfd. */
  why="fresh listener attach";
  if(rp_phase("attach"))goto fail;
  int64_t attach_end=monotonic_ms(NULL);if(attach_end<0)goto fail;
  attach_end+=29000;if(attach_end>end-12000)attach_end=end-12000;
  for(;;){
   int64_t t=monotonic_ms(NULL);if(t<0||t>=attach_end||!rp_prerequisites())goto fail;
   struct flame_epoch g=rp_kernel_epoch(c);
   if(!flame_epoch_eq(g,current)||state(c)!=1)goto fail;
   /* A failed already-claimed attach is terminal; never re-start it. */
   struct flame_epoch a=rp_prop_epoch(RP_ATTEMPT_EPOCH);
   if(a.state==FLAME_EPOCH_INVALID||
      (a.state==FLAME_EPOCH_VALID&&!flame_epoch_eq(a,current)))goto fail;
   /* Init publishes "running" after scheduling the child; the attempt
    * property can transiently precede that publication. A stopped child
    * is never eligible for ACK here; let the finite budget expire instead
    * of confusing a legitimate launch race with an additional retry. */
   if(rp_listener_current(current,true))break;
   if(pause_ms(NULL,100))goto fail;
  }
 }
 why="real current catalog plus endpoint";
 if(!rp_link_current(c,current,ep,end)||!rp_listener_current(current,reattached))goto fail;
 /* No fake sensor catalog, no default-only success. The probe requires
  * real stock RAM mandatory DB + all actual SSC SUIDs + VSC responses.
  * It does not claim full Android 37-descriptor equality; SensorService
  * still performs its own unchanged exact reconnect guard. */
 if(flame_inventory_ready(current.value,end)!=1)goto fail;
 why="final stable epoch/endpoint/listener";
 if(!rp_link_current(c,current,ep,end)||!rp_listener_current(current,reattached))goto fail;
 if(rp_phase("ready"))goto fail;
 __android_log_print(ANDROID_LOG_INFO,TAG,"SSC runtime transport inventory ready epoch=%u reattach=%d; one HAL retry eligible, Android handle equality unproven",current.value,reattached);
 return 0;
fail:
 __android_log_print(ANDROID_LOG_ERROR,TAG,"SSC runtime recovery failed at %s; no auto retry, no forced SSR, no false ready",why);
 (void)rp_phase("failed");return 1;
}
