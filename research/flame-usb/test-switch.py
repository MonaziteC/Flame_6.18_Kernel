# SPDX-License-Identifier: GPL-2.0-only
"""Compile the patched C function bodies against failure-injecting hardware stubs."""
import pathlib, subprocess, sys, tempfile, re

src = pathlib.Path(sys.argv[1]) / 'drivers'
qmp = (src/'phy/qualcomm/phy-qcom-qmp-combo.c').read_text()
dp = (src/'gpu/drm/msm/dp/dp_ctrl.c').read_text()

def extract(source, name):
    return re.search(r'^static (?:int|void) '+name+r'\(.*?^}', source, re.M|re.S)[0]

c = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
enum typec_orientation {TYPEC_ORIENTATION_NONE, NORMAL, REVERSE};
#define TYPEC_ORIENTATION_REVERSE REVERSE
#define QMPPHY_MODE_USB3_ONLY USB_ONLY
#define QMPPHY_MODE_DP_ONLY DP_ONLY
enum {QMPPHY_MODE_USB3DP, DP_ONLY, USB_ONLY};
enum {TYPEC_STATE_SAFE, TYPEC_STATE_USB, A,B,C,TYPEC_DP_STATE_D,E};
#define USB_TYPEC_DP_SID 0xff01

#define SW_RESET 1
#define QSERDES_DP_PHY_PD_CTL 0
#define DP_PHY_PD_CTL_PSR_PWRDN 1

#define mutex_lock(...) ((void)0)
#define mutex_unlock(...) ((void)0)
#define dev_err(...) ((void)0)
#define drm_dbg_dp(...) ((void)0)
#define qmp_configure_lane(...) ((void)0)
#define __iomem
struct qmp_combo;
struct qmp_phy_cfg {
 int regs[1];
 void (*dp_aux_init)(struct qmp_combo *);
 void (*configure_dp_tx)(struct qmp_combo *);
 int (*configure_dp_phy)(struct qmp_combo *);
};
struct qmp_combo {
 const struct qmp_phy_cfg *cfg;
 void *com, *pcs;
 int init_count, usb_init_count, dp_init_count, qmpphy_mode;
 bool flame_fixed, flame_pipe_failed, dp_powered_on;
 enum typec_orientation orientation;
 void *usb_phy, *dp_tx, *dp_tx2;
 struct {int lanes;} dp_opts;
};
struct phy {struct qmp_combo *q;};
#define phy_get_drvdata(p) ((p)->q)
static int pipe_refs, failures, aux_calls, programmed, stage, down, common, votes;
static void aux(struct qmp_combo *q){assert(q->dp_init_count); aux_calls++;}
static void tx(struct qmp_combo *q){}
static int pll(struct qmp_combo *q){return stage==2?-ETIMEDOUT:0;}
static int qmp_combo_dp_serdes_init(struct qmp_combo *q){return stage==1?-EINVAL:0;}
#define writel(...) (++down)
typedef unsigned int u32;
#define BIT(n) (1u<<(n))
#define QPHY_PCS_POWER_DOWN_CONTROL 0
#define SW_PWRDN 1
static u32 regs[8],pcs;
#define reg(b,o) (*(u32*)((char*)(b)+(o)))
#define qphy_setbits(b,o,v) (reg(b,o)|=(v))
#define qphy_clrbits(b,o,v) (reg(b,o)&=~(v))
#undef writel
#define writel(v,a) (*(u32*)(a)=(v),programmed++)
"""
header=(src/'phy/qualcomm/phy-qcom-qmp-dp-com-v3.h').read_text()
c+='\n'.join(re.findall(r'^#define (?:QPHY_V3_DP_COM_|SW_PORTSELECT_|SW_USB3PHY_|SW_DPPHY_|USB3_MODE|DP_MODE).*$',header+'\n'+qmp,re.M))+'\n'
c+=extract(qmp,'qmp_combo_program_com')+'\n'
c+=r"""
#undef writel
#define writel(...) (++down)
static int qmp_combo_usb_power_off(void *p){assert(pipe_refs==1); pipe_refs--; return 0;}
static int qmp_combo_usb_power_on(void *p){
 assert(!pipe_refs);
 if(failures){failures--;return -ETIMEDOUT;}
 pipe_refs++;return 0;
}
static int qmp_combo_com_exit(struct qmp_combo *q,bool force){
 assert(!force && q->init_count>0);q->init_count--;return 0;
}
typedef unsigned char u8;
struct msm_dp_ctrl_private {
 struct phy *phy;
 struct {u8 dpcd[1];} *panel;
 struct {struct {int num_lanes,rate;} link_params;} *link;
 struct {struct {int lanes,link_rate,ssc;} dp;} phy_opts;
 bool link_clks_on,link_phy_on;
 int msm_dp_ctrl;
 void *dev;
};
#define drm_dp_max_downspread(p) 0
static int phy_configure(void *p,void *opts){return stage==3?-EINVAL:0;}
static int phy_power_on(void *p){assert(!common);if(stage==4)return -ETIMEDOUT;common++;return 0;}
static int phy_power_off(void *p){assert(common==1);common--;return 0;}
static int dev_pm_opp_set_rate(void *p,int rate){
 if (stage==5 && rate) return -EIO;
 votes=!!rate; return 0;
}
static int msm_dp_ctrl_link_clk_enable(int *p){
 assert(common&&votes);return stage==6?-EIO:0;
}
"""
for func in ('flame_orient','flame_mux','qmp_combo_usb_exit','qmp_combo_dp_power_on'):
    c += extract(qmp,func)+'\n'
for func in ('msm_dp_ctrl_link_phy_off','msm_dp_ctrl_enable_mainlink_clocks'):
    c += extract(dp,func)+'\n'
c += r"""
int main(void) {
 struct qmp_phy_cfg cfg={{0},aux,tx,pll};
 struct qmp_combo q={.com=regs,.pcs=&pcs,.cfg=&cfg,.flame_fixed=true,.orientation=NORMAL};
 struct phy phy={&q};
 assert(flame_orient(&q,REVERSE)==0 && !programmed);
 for(int i=0;i<2;i++){
  q.qmpphy_mode=i?QMPPHY_MODE_USB3DP:USB_ONLY;
  qmp_combo_program_com(&q);
  assert(regs[0]==(i?3:1) && regs[7]==(i?0:3) && regs[4]==3 && (pcs&1));
  assert(!flame_mux(&q,0,TYPEC_STATE_USB));
  assert(!flame_mux(&q,0,TYPEC_STATE_SAFE));
  assert(flame_mux(&q,USB_TYPEC_DP_SID,C)==-EOPNOTSUPP);
  assert(flame_mux(&q,USB_TYPEC_DP_SID,E)==-EOPNOTSUPP);
  assert(flame_mux(&q,USB_TYPEC_DP_SID,TYPEC_DP_STATE_D)==(i?0:-EOPNOTSUPP));
 }
 q.dp_init_count=q.init_count=1;
 assert(!flame_orient(&q,NORMAL) && !pipe_refs && aux_calls==1);
 q.usb_init_count=pipe_refs=1;q.init_count=2;
 for(int i=0;i<10000;i++){
  assert(!flame_orient(&q,i%2?NORMAL:REVERSE));
  assert(!flame_orient(&q,TYPEC_ORIENTATION_NONE));
  assert(regs[0]==3 && regs[1]==0 && regs[4]==(i%2?2:3) && regs[7]==0);
  assert(pipe_refs==1&&q.init_count==2&&q.usb_init_count==1&&q.dp_init_count==1);
 }
 q.dp_powered_on=true;
 assert(flame_orient(&q,REVERSE)==-EBUSY && q.orientation==NORMAL);
 q.dp_powered_on=false;
 failures=1;
 assert(flame_orient(&q,REVERSE)==-ETIMEDOUT&&q.orientation==NORMAL&&pipe_refs==1);
 failures=2;
 assert(flame_orient(&q,REVERSE)==-ETIMEDOUT&&q.flame_pipe_failed&&!pipe_refs);
 assert(!flame_orient(&q,NORMAL)&&pipe_refs==1&&!q.flame_pipe_failed);
 failures=2;
 assert(flame_orient(&q,REVERSE)==-ETIMEDOUT);
 assert(!qmp_combo_usb_exit(&phy)&&!q.usb_init_count&&!pipe_refs&&q.init_count==1);
 q.dp_opts.lanes=4;
 assert(qmp_combo_dp_power_on(&phy)==-EINVAL&&!q.dp_powered_on);
 q.dp_opts.lanes=2;
 for(stage=1;stage<=2;stage++)
  assert(qmp_combo_dp_power_on(&phy)==(stage==1?-EINVAL:-ETIMEDOUT)&&!q.dp_powered_on);
 assert(down==2);
 stage=0;assert(!qmp_combo_dp_power_on(&phy)&&q.dp_powered_on);
 struct msm_dp_ctrl_private ctrl={.phy=&phy};
 typeof(*ctrl.panel) panel={0};typeof(*ctrl.link) link={{2,540000}};
 ctrl.panel=&panel;ctrl.link=&link;
 for(stage=3;stage<=6;stage++){
  assert(msm_dp_ctrl_enable_mainlink_clocks(&ctrl)<0);
  msm_dp_ctrl_link_phy_off(&ctrl);
  assert(!ctrl.link_phy_on&&!votes&&!common);
 }
 stage=0;assert(!msm_dp_ctrl_enable_mainlink_clocks(&ctrl)&&common&&votes);
 ctrl.link_clks_on=true;
 assert(!msm_dp_ctrl_enable_mainlink_clocks(&ctrl)&&common==1);
 msm_dp_ctrl_link_phy_off(&ctrl);msm_dp_ctrl_link_phy_off(&ctrl);assert(!common);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe=pathlib.Path(tmp)/'switch'
    subprocess.run(['cc','-std=gnu11','-O2','-fsanitize=undefined','-fno-sanitize-recover=all',
                    '-x','c','-','-o',exe],input=c,text=True,check=True)
    subprocess.run([exe],check=True)
print('PASS: 10000 flips, mode limits, PIPE recovery, DP PHY and link failures')
