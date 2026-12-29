/* Execute the production C state machine against deterministic inputs, never a device. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define FL_COLD "cold"
#define FL_PRIMARY "primary"
enum testcase {normal, ordinary_late, ordinary_no_card, nominal_recovery, sticky, stale_cold, wrong_primary, malformed, claimed, bad_source, timeout_stop, old_alive, third_gen, wrong_report, marker_retires, source_lost, transient_primary, consumed_in_finish, stale_at_start, missing_auth, no_pidfd, guard_lost, no_reentry, null_prop, too_late, num_cases};
static const char*names[]={"normal", "card late within hold", "ordinary no card", "nominal single recovery","cold plus primary","stale cold","wrong primary","malformed","early claimed","bad source","stop timeout","old alive after handoff","third generation","new pid wrong report","retired no new primary","source lost after stop","primary vanishes","owner consumed in finish","stale at start","missing pid authority","pin denied","lost before stop","ready not reentrant","neither report","card after deadline"};
static enum testcase mode;
static const char *stage;static int64_t tick;
static int live, authority, primary, cold, writes,stops,starts,pins,closes, guardcount,readcount;
static bool fl_stage(const char*s){return !strcmp(stage,s);}
static int err(const char*s){(void)s;return 1;}
static bool fl_transition(const char*from,const char*to){if(!fl_stage(from))return false;stage=to;writes++;if(!strcmp(to,"recovery_stop"))stops++;if(!strcmp(to,"recovery_start")){starts++;if(mode!=marker_retires)primary=mode==wrong_report?333:202;if(mode==third_gen){authority=333;live=333;primary=333;}}return true;}
static bool ready(void){return true;}
static bool flame_card_ready(void){guardcount++;return mode!=claimed && mode!=ordinary_no_card && !(mode==ordinary_late&&tick<40000) && !(mode==too_late&&tick<=60000)&&!(mode==guard_lost&&guardcount>1)&&!(mode==consumed_in_finish&&fl_stage("recovery_start"));}
static int run(const char*s){assert(!strcmp(s,"inspect"));return mode==bad_source||(mode==source_lost&&stops);}
static int fl_prop_pid(const char*s){if(!strcmp(s,FL_COLD))return cold;if(mode==transient_primary&&fl_stage("recovery_start")&&++readcount>=3)return 0;return primary;}
static int fl_authority(void){return authority;}
static int fl_alive(int fd){return mode==old_alive&&fd==101?1:fd==live;}
static int fl_pidfd(int p){if(mode==no_pidfd)return -1;pins++;return p;}
static void fl_close(int fd){assert(fd>1);closes++;}
static int64_t fl_now(void){return tick;}
static void fl_pause(void){tick+=200;if(fl_stage("recovery_stop")&&mode!=timeout_stop){live=202;authority=202;}if(mode==stale_at_start&&fl_stage("recovery_stop")){cold=999;}}
#include "after/flame_recovery.h"
static void go(enum testcase tc,const char*expected,int stop,int start){
 mode=tc;stage="verified_hold";tick=0;pins=closes=writes=stops=starts=readcount=guardcount=0;live=authority=101;primary=0;cold=101;
 switch(tc){
 case normal: case ordinary_late: case ordinary_no_card: case too_late: cold=0;primary=101;break;
 case sticky:primary=101;break;case stale_cold:cold=888;break;case wrong_primary:cold=0;primary=888;break;case malformed:cold=-1;break;case missing_auth:authority=-1;break;case no_reentry:stage="ready";break;case null_prop:cold=0;break;default:break;}
 (void)flame_cycle();
 if(strcmp(stage,expected)||stops!=stop||starts!=start||pins!=closes){fprintf(stderr,"FAIL %s: stage=%s stops=%d starts=%d pins=%d closes=%d\n",names[tc],stage,stops,starts,pins,closes);assert(0);}if(!strcmp(stage,"ready")||!strcmp(stage,"blocked")){int previous=writes;flame_cycle();assert(writes==previous);}printf("PASS %-30s %s %d:%d\n",names[tc],stage,stops,starts);
}
int main(void){
go(normal,"ready",0,0);go(ordinary_late,"ready",0,0);go(ordinary_no_card,"blocked",0,0);go(nominal_recovery,"ready",1,1);
go(sticky,"blocked",0,0);go(stale_cold,"blocked",0,0);go(wrong_primary,"blocked",0,0);go(malformed,"blocked",0,0);
go(claimed,"blocked",0,0);go(bad_source,"blocked",0,0);go(timeout_stop,"recovery_stop",1,0);go(old_alive,"recovery_stop",1,0);
go(third_gen,"blocked",1,1);go(wrong_report,"blocked",1,1);go(marker_retires,"blocked",1,1);
go(source_lost,"recovery_stop",1,0);go(transient_primary,"blocked",1,1);go(consumed_in_finish,"blocked",1,1);
go(stale_at_start,"blocked",1,1);go(missing_auth,"blocked",0,0);go(no_pidfd,"blocked",0,0);go(guard_lost,"blocked",0,0);
go(no_reentry,"ready",0,0);go(null_prop,"blocked",0,0);go(too_late,"blocked",0,0);
printf("%d actual production C transitions checked; not on-device evidence.\n",num_cases);return 0;}
