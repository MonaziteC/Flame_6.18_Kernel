/* SPDX-License-Identifier: Apache-2.0
 * One physical next-generation AP listener repair while stock HAL is live.
 * No remoteproc writes, new HAL starts, fake events or readiness publication.
 * Instantiated only after the proven original cold registration and epoch.
 */
#define RP_WATCH_SVC "init.svc.vendor.flame-ssc-watch"
#define RP_WATCH_STARTED RP_BASE "watch_started"
#define RP_WATCH_RUNNING RP_BASE "watch_running_observed"
#define RP_PROACTIVE_ARM RP_BASE "proactive_attempted"
#define RP_PROACTIVE_LISTENER RP_BASE "proactive_listener_started"
#define RP_PROACTIVE_PHASE RP_BASE "proactive_phase"

static bool rp_watch_base(void){
 return paired()&&prop_is(SEED_PROP,"1")&&prop_is(SSC_READY_PROP,"1")&&
  prop_is(HAL_RELEASE_PROP,"1")&&prop_is(RP_FIRST_STARTED,"1")&&
  prop_is("sys.boot_completed","1")&&prop_is(RP_PHASE,"idle")&&
  prop_is(RP_ARM,"0")&&prop_is(RP_WATCH_STARTED,"1")&&
  prop_is(RP_WATCH_RUNNING,"1")&&prop_is(RP_WATCH_SVC,"running");
}
static bool rp_watch_active(bool claimed){
 return rp_watch_base()&&prop_is(RP_PROACTIVE_ARM,claimed?"1":"0")&&
  (prop_is(HAL_SVC,"running")||(claimed&&prop_is(HAL_SVC,"stopped")));
}
static int rp_live_phase(const char *s){
 if(__system_property_set(RP_PROACTIVE_PHASE,s))return -1;
 __android_log_print(ANDROID_LOG_INFO,TAG,"SSC proactive AP-only phase=%s",s);return 0;
}
/* Same exact physical kernel state/native DAC+EA/unique actual QRTR check
 * as dead gate, but permit live HAL while exclusive watcher owns the flow.
 * A changed or missing physical epoch is terminal, never a new claim. */
static int rp_watch_physical(struct ctx*c,struct flame_epoch expected,bool claimed,int64_t end){
 if(!rp_watch_active(claimed)||!flame_epoch_eq(expected,rp_kernel_epoch(c)))return -1;
 if(state(c)!=1)return 0;
 int64_t now=monotonic_ms(NULL);if(now<0||now>=end)return -1;
 int64_t limit=now+LOOKUP_MS;if(limit>end)limit=end;
 int r=lookup(c,limit);if(r!=1)return r;
 if(!flame_epoch_eq(expected,rp_kernel_epoch(c))||!rp_watch_active(claimed))return -1;
 return state(c)==1&&flame_epoch_eq(expected,rp_kernel_epoch(c))?1:0;
}
static bool rp_watch_link_current(struct ctx*c,struct flame_epoch expected,struct sockaddr_qrtr ep,int64_t end){
 return rp_watch_physical(c,expected,true,end)==1&&rp_same_endpoint(ep,c->endpoint);
}
/* A successful AP-only repair can be reused by the separate R10 dead gate,
 * but never bypass its fresh physical epoch and complete actual inventory.
 * Exact listener epoch/attempt and init latches are mandatory; no second
 * register if watcher failed after starting the one native listener. */
static bool rp_prepaired_current(struct flame_epoch boot,struct flame_epoch listener){
 return boot.state==FLAME_EPOCH_VALID&&boot.value!=UINT32_MAX&&
  listener.state==FLAME_EPOCH_VALID&&listener.value==boot.value+1u&&
  prop_is(RP_WATCH_RUNNING,"1")&&prop_is(RP_WATCH_SVC,"stopped")&&
  prop_is(RP_PROACTIVE_ARM,"1")&&prop_is(RP_PROACTIVE_LISTENER,"1")&&
  prop_is(RP_PROACTIVE_PHASE,"listener_ready")&&rp_listener_current(listener,true);
}
static int rp_proactive(struct ctx*c,struct flame_epoch boot,struct flame_epoch target){
 /* No timeout while healthy, but one whole AP repair has a hard alarm.
  * Listener native attach still has its original 27s hard limit. */
 alarm(48);int64_t start=monotonic_ms(NULL);if(start<0)return 1;
 int64_t end=start+45000,phys_end=start+9000;
 const char *why="physical next-generation endpoint";
 if(boot.state!=FLAME_EPOCH_VALID||boot.value==UINT32_MAX||
    target.state!=FLAME_EPOCH_VALID||target.value!=boot.value+1u)goto fail;
 for(;;){
  if(!rp_watch_active(false))return 0; /* death before claim: dead gate owns */
  int64_t t=monotonic_ms(NULL);if(t<0||t>=phys_end)goto fail;
  int r=rp_watch_physical(c,target,false,phys_end);
  if(r<0)goto fail;
  if(r==1)break;
  if(pause_ms(NULL,200))goto fail;
 }
 struct sockaddr_qrtr ep=c->endpoint;
 why="original listener generation and unclaimed attach";
 if(!rp_watch_active(false)||!flame_epoch_eq(boot,rp_prop_epoch(RP_LISTENER_EPOCH))||
    rp_prop_epoch(RP_ATTEMPT_EPOCH).state!=FLAME_EPOCH_ABSENT||
    !flame_epoch_eq(target,rp_kernel_epoch(c)))goto fail;
 if(rp_set_epoch(RP_EPOCH,target.value)||rp_live_phase("seen"))goto fail;
 /* Init is the sole setter of the proactive attempt latch. It accepts
  * the real seen phase only while the existing HAL was actually running.
  * It serializes with the dead gate via watcher lifecycle. */
 why="exclusive init proactive claim";
 int64_t claim_end=monotonic_ms(NULL);if(claim_end<0)goto fail;
 claim_end+=1200;if(claim_end>end)claim_end=end;
 for(;;){
  if(prop_is(RP_PROACTIVE_ARM,"1"))break;
  if(!rp_watch_base())goto fail;
  if(!prop_is(HAL_SVC,"running")){
   /* Init may have claimed during HAL death. Recheck latch, otherwise
    * exit before native attach and let the separate dead gate run. */
   if(prop_is(RP_PROACTIVE_ARM,"1"))break;
   goto fail;
  }
  int64_t t=monotonic_ms(NULL);if(t<0||t>=claim_end||pause_ms(NULL,50))goto fail;
 }
 if(!rp_watch_active(true)||!rp_watch_link_current(c,target,ep,end)||
    !flame_epoch_eq(boot,rp_prop_epoch(RP_LISTENER_EPOCH))||
    rp_prop_epoch(RP_ATTEMPT_EPOCH).state!=FLAME_EPOCH_ABSENT)goto fail;
 /* Only a superseded old AP listener. Never stop/start a HAL here. */
 why="retire old AP listener";
 if(prop_is(LISTENER_SVC,"running")){
  if(rp_live_phase("retire"))goto fail;
  int64_t stop_end=monotonic_ms(NULL);if(stop_end<0)goto fail;
  stop_end+=6000;if(stop_end>end)stop_end=end;
  while(!prop_is(LISTENER_SVC,"stopped")){
   int64_t t=monotonic_ms(NULL);if(t<0||t>=stop_end||!rp_watch_active(true)||pause_ms(NULL,100))goto fail;
  }
 }else if(!prop_is(LISTENER_SVC,"stopped"))goto fail;
 why="same actual endpoint before exclusive attach";
 if(!prop_is(LISTENER_SVC,"stopped")||!rp_watch_link_current(c,target,ep,end)||
    !flame_epoch_eq(boot,rp_prop_epoch(RP_LISTENER_EPOCH))||
    rp_prop_epoch(RP_ATTEMPT_EPOCH).state!=FLAME_EPOCH_ABSENT)goto fail;
 /* Avoid starting native child if its original 27s alarm plus final
  * verification cannot fit in the whole watcher budget; normal dead gate
  * may still attach later if the process-attempt latch was never used. */
 int64_t attach_start=monotonic_ms(NULL);if(attach_start<0||end-attach_start<29000)goto fail;
 why="fresh actual native AP listener";
 if(rp_live_phase("attach"))goto fail;
 int64_t attach_end=attach_start+28000;if(attach_end>end-1000)attach_end=end-1000;
 for(;;){
  int64_t t=monotonic_ms(NULL);if(t<0||t>=attach_end||!rp_watch_active(true))goto fail;
  if(!flame_epoch_eq(target,rp_kernel_epoch(c))||state(c)!=1)goto fail;
  struct flame_epoch a=rp_prop_epoch(RP_ATTEMPT_EPOCH);
  if(a.state==FLAME_EPOCH_INVALID||(a.state==FLAME_EPOCH_VALID&&!flame_epoch_eq(a,target)))goto fail;
  if(rp_listener_current(target,true))break;
  if(pause_ms(NULL,100))goto fail;
 }
 why="final actual new-epoch AP registration";
 if(!prop_is(RP_PROACTIVE_LISTENER,"1")||!rp_watch_link_current(c,target,ep,end)||
    !rp_listener_current(target,true))goto fail;
 if(rp_live_phase("listener_ready"))goto fail;
 __android_log_print(ANDROID_LOG_INFO,TAG,"Physical SLPI +1 AP listener genuinely registered; live HAL/config/sample recovery NOT proven; no HAL start or stop");
 return 0;
fail:
 __android_log_print(ANDROID_LOG_ERROR,TAG,"SSC proactive AP-only failure at %s; no retry/forced SSR/HAL restart",why);
 (void)rp_live_phase("failed");return 1;
}
static int rp_watch(struct ctx*c){
 /* Init can publish running after the child starts. Bounded initial wait
  * only; the dead gate fallback may start if watch never ran. */
 int64_t start=monotonic_ms(NULL);if(start<0)return 1;
 while(!rp_watch_active(false)){
  int64_t t=monotonic_ms(NULL);if(t<0||t-start>=1200||!prop_is(HAL_SVC,"running")||
    !prop_is(RP_ARM,"0")||pause_ms(NULL,50))return 1;
 }
 struct flame_epoch boot=rp_prop_epoch(RP_BOOT_EPOCH),old=rp_prop_epoch(RP_LISTENER_EPOCH);
 if(!flame_epoch_eq(boot,old)||boot.value==UINT32_MAX||
    rp_prop_epoch(RP_ATTEMPT_EPOCH).state!=FLAME_EPOCH_ABSENT||rp_live_phase("watching"))return 1;
 for(;;){
  if(!rp_watch_active(false))return 0;
  struct flame_epoch current=rp_kernel_epoch(c);
  if(current.state!=FLAME_EPOCH_VALID||current.value<boot.value||current.value>boot.value+1u)return 1;
  if(current.value==boot.value+1u)return rp_proactive(c,boot,current);
  /* Healthy: only one read-only exact sysfs counter per second. No QRTR,
   * sensors, wake lock or alarm timer that can wake the suspended system. */
  if(pause_ms(NULL,1000))return 1;
 }
}
