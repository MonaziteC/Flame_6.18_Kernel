"""Compile and run the candidate C decision functions with an isolated fault-injecting regmap model; no device or synthetic runtime authority."""
from pathlib import Path
import subprocess as S
import sys,tempfile
tmp=tempfile.TemporaryDirectory()
W=Path(tmp.name)
src=Path(sys.argv[1]).read_text()
def fun(name,static=True):
 start=src.index(('static ' if static else '')+'int '+name+'('); i=src.index('{',start); dep=1; j=i+1
 while dep: dep+=(src[j]=='{')-(src[j]=='}'); j+=1
 return src[start:j]
phys=fun('cs35l36_flame_open_protected_locked'); phase=fun('cs35l36_flame_try_pending_locked')
h=r'''
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
typedef uint64_t u64;
#define SINGLE_DEPTH_NESTING 1
#define lockdep_assert_held(x) ((void)0)
#define mutex_lock(x) ((void)0)
#define mutex_lock_nested(x,y) ((void)0)
#define mutex_unlock(x) ((void)0)
#define dev_info(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_err_ratelimited(...) ((void)0)
#define usleep_range(a,b) ((void)0)
#define CS35L36_ASP_FRAME_CTRL 3
#define CS35L36_ASP_RX_WIDTH_MASK 15
#define CS35L36_ASP_WIDTH_32 4
#define CS35L36_ASP_RX_WIDTH_SHIFT 0
#define CS35L36_AMP_GAIN_CTRL 4
#define FLAME_OEM_PCM_GAIN (17U << 5)
#define FLAME_SAFE_GAIN_MASK (31U << 5)
struct cs35l36_private { int side,powered,source,unmuted,gain,flame_gate_fault; struct cs35l36_private* regmap; };
struct cs35l36_flame_dapm_gate { struct cs35l36_private *t,*b; int dead,requested_top,requested_bottom,active_acdb,request_acdb; u64 request_generation,rejected_generation; void *ctx; int(*check_locked)(void*,u64*);int(*media_locked)(void*,u64); };
static int seq,fail,forbid,side,vol,ack,cal;
static u64 lifetime;
static struct cs35l36_private top,bottom;
static int op(void) { return ++seq == fail ? -EIO:0; }
static int cs35l36_flame_fault_status_locked(struct cs35l36_private*c){return c->flame_gate_fault?-EIO:op();}
static int cs35l36_flame_expect_locked(struct cs35l36_private*c,int reg,int mask,int val){return op();}
static int cs35l36_flame_closed_check_locked(struct cs35l36_private*c){return c->powered||c->source||c->unmuted?-EIO:op();}
static int cs35l36_flame_vi_config_locked(struct cs35l36_private*c,bool t){return c->side!=(!t)||c->gain||c->powered||c->unmuted||c->source?-EIO:op();}
static int cs35l36_flame_power_muted_locked(struct cs35l36_private*c){assert(!c->source&&!c->unmuted);if(forbid&&c==&top)assert(!"left powered on SAFE");int r=op();if(!r)c->powered=1;return r;}
static int cs35l36_flame_power_check_locked(struct cs35l36_private*c){return (!c->powered||c->unmuted||c->source)?-EIO:op();}
static int regmap_write_bits(struct cs35l36_private*c,int reg,int mask,int v){assert(reg==4&&mask==FLAME_SAFE_GAIN_MASK&&v==FLAME_OEM_PCM_GAIN);assert((!forbid||c==&bottom)&&c->powered&&!c->unmuted&&!c->source);int r=op();if(!r)c->gain=v;return r;}
static int cs35l36_flame_vi_route_locked(struct cs35l36_private*c,bool t,unsigned gain){return c->side!=(!t)||c->gain!=gain?-EIO:op();}
static int cs35l36_flame_select_pcm_locked(struct cs35l36_private*c){assert(c->powered&&!c->unmuted);if(forbid&&c==&top)assert(!"left selected on SAFE");int r=op();if(!r)c->source=1;return r;}
static int cs35l36_flame_unmute_locked(struct cs35l36_private*c){assert(c->source&&c->powered&&c->gain==FLAME_OEM_PCM_GAIN);if(forbid)assert(c==&bottom&&c->gain==FLAME_OEM_PCM_GAIN&&!top.source&&!top.powered&&!top.unmuted);int r=op();if(!r)c->unmuted=1;return r;}
static int cs35l36_flame_on_check_locked(struct cs35l36_private*c){return c->powered&&c->source&&c->unmuted?op():-EIO;}
static int cs35l36_flame_close_locked(struct cs35l36_private*c){c->powered=c->source=c->unmuted=c->gain=0;return 0;}
static int route(void *ctx,u64 *gen){*gen=lifetime;return cal;}
static int media(void *ctx,u64 gen){return gen!=lifetime?-ESTALE:ack;}
'''
main=r'''
static void setup(struct cs35l36_flame_dapm_gate*g,int target) {
 memset(&top,0,sizeof(top));memset(&bottom,0,sizeof(bottom));bottom.side=1;top.regmap=&top;bottom.regmap=&bottom;
 memset(g,0,sizeof(*g));g->t=&top;g->b=&bottom;g->check_locked=route; g->media_locked=media; 
 g->requested_bottom=1;g->requested_top=target==513;cal=ack=g->request_acdb=target;g->request_generation=lifetime=7;seq=fail=0; forbid=(target==514);
}
static void muted(void){assert(!top.powered&&!top.source&&!top.unmuted&&!top.gain&&!bottom.powered&&!bottom.source&&!bottom.unmuted&&!bottom.gain);}
int main(void){
 struct cs35l36_flame_dapm_gate gate;
 int ntests=0;
 for(int target=513;target<=514;target++){
  setup(&gate,target);ack=-EAGAIN;
  assert(!cs35l36_flame_try_pending_locked(&gate,true,target,7));muted();assert(!seq);ntests++;
  assert(cs35l36_flame_try_pending_locked(&gate,false,0,0)==-EAGAIN);muted();ntests++;
  ack=1027-target;assert(cs35l36_flame_try_pending_locked(&gate,false,0,0)==-EXDEV);muted();ntests++;
  ack=-EKEYREJECTED;assert(cs35l36_flame_try_pending_locked(&gate,false,0,0)==-EKEYREJECTED);muted();ntests++;
  ack=target;assert(!cs35l36_flame_try_pending_locked(&gate,false,0,0));assert(gate.active_acdb==target);ntests++;
 }
 for(int target=513;target<=514;target++) {
  setup(&gate,target); assert(!cs35l36_flame_try_pending_locked(&gate,0,0,0));
  assert(gate.active_acdb==target);assert(bottom.unmuted);assert(top.unmuted==(target==513));assert(bottom.gain==FLAME_OEM_PCM_GAIN&&top.gain==(target==513?FLAME_OEM_PCM_GAIN:0));ntests++;
  int n=seq;
  for(int f=1;f<=n;f++){setup(&gate,target);fail=f;assert(cs35l36_flame_try_pending_locked(&gate,0,0,0)<0);muted();assert(top.flame_gate_fault&&bottom.flame_gate_fault);assert(!gate.active_acdb);ntests++;}
 }
 setup(&gate,514);ack=-EAGAIN;assert(!cs35l36_flame_try_pending_locked(&gate,1,514,7));assert(!seq);muted();ntests++;
 assert(cs35l36_flame_try_pending_locked(&gate,0,0,0)==-EAGAIN);muted();ntests++;
 ack=514;assert(!cs35l36_flame_try_pending_locked(&gate,0,0,0));assert(bottom.unmuted&&!top.unmuted);ntests++;
 for(int code=0;code<8;code++){setup(&gate,514);switch(code){case 0:cal=513;break;case 1:ack=513;break;case 2:ack=-EIO;break;case 3:lifetime++;break;case 4:gate.requested_top=1;break;case 5:gate.dead=1;break;case 6:gate.rejected_generation=7;break;case 7:lifetime=0;break;}
 assert(cs35l36_flame_try_pending_locked(&gate,0,0,0)<0);assert(seq==0);muted();ntests++;}
 setup(&gate,514);gate.requested_bottom=0;assert(!cs35l36_flame_try_pending_locked(&gate,0,0,0));assert(seq==0);muted();ntests++;
 setup(&gate,513);gate.requested_top=0;assert(!cs35l36_flame_try_pending_locked(&gate,0,0,0));assert(seq==0);muted();ntests++;
 printf("PASS %d candidate-C gate cases; every physical verification/write position fail-injected; no device audio result.\n",ntests);
}
'''
p=W/'test-physical.c';p.write_text(h+phys+'\n'+phase+main);S.run(['cc','-std=gnu11','-O2','-o',str(W/'test-physical'),str(p)],check=True);S.run([str(W/'test-physical')],check=True)
