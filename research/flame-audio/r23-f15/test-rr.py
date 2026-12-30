"""Extract the actual NT37280 command writer and state transition. Stub DSI and inject per-command faults."""
import tempfile,subprocess,sys
from pathlib import Path
p=(Path(sys.argv[1])/'drivers/gpu/drm/panel/panel-lg-nt37280-lh568wf3-ed01.c').read_text()
cmd=p[p.index('static int nt37280_apply_refresh_dcs'):p.index('static int nt37280_lp_apply')]
branch=p[p.index('	if (request == 60 || request == 90)'):p.index('	if (request > DRM_FLAME_LP1_HIGH)')]
src=r"""
#include <errno.h>
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#define FLAME_NT37280_NORMAL 0
#define FLAME_NT37280_UNCERTAIN 2
#define MIPI_DCS_SET_GAMMA_CURVE 0x26
#define dev_info_ratelimited(...) ((void)0)
static int lock, count, fail, fail2, host, rate, gamma;
#define mutex_lock(x) assert(lock++==0)
#define mutex_unlock(x) assert(--lock==0)
#define msm_dsi_host_flame_set_vrefresh(h,r) (host=(r))
struct mipi_dsi_multi_context { void *dsi; int accum_err; };
struct nt37280_lh568wf3_ed01 { void *dsi; struct {int phase;} lp; unsigned initialized_hz; bool brightness_valid,io_ready; };
#define mipi_dsi_dcs_write_seq_multi(d,c,v,...) do { if(!(d)->accum_err){assert(lock==1);count++;if(count==fail||count==fail2)(d)->accum_err=-EIO;else {if(c==0xbb)rate=v;if(c==0x26)gamma=v;}}}while(0)
"""+cmd+"""
static int apply(struct nt37280_lh568wf3_ed01 *ctx,unsigned request){int ret;
"""+branch+r"""
return -EINVAL;}
int main(void){
 for(unsigned a=60;a<=90;a+=30){
  unsigned b=150-a;
  struct nt37280_lh568wf3_ed01 t={.io_ready=true,.initialized_hz=a};
  host=a; count=fail=fail2=0;
  assert(!apply(&t,a)&&!count);
  t.lp.phase=1;assert(apply(&t,b)==-EIO&&!count);t.lp.phase=0;
  t.io_ready=false;assert(apply(&t,b)==-EIO&&!count);t.io_ready=true;
  assert(!apply(&t,b)&&host==b&&t.initialized_hz==b&&count==10);
  assert(rate==(b==60?16:144)&&gamma==(b==60?1:2));
  for(int i=1;i<=10;i++){
   fail=i;count=0;
   assert(apply(&t,a)==-EIO&&count==i+10&&host==b&&t.initialized_hz==b&&!lock);
   assert(rate==(b==60?16:144)&&gamma==(b==60?1:2));
  }
  count=0;fail=2;fail2=3;
  assert(apply(&t,a)==-EIO&&t.lp.phase==2&&!t.initialized_hz&&host==b&&!lock);
 }
 puts("PASS 60/90 both directions, redundant requests, LP/off, 20 DCS failures, 2 failed restores");
}
"""
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'test'
 subprocess.run(['cc','-x','c','-','-o',exe],input=src,text=True,check=True)
 subprocess.run([exe],check=True)
