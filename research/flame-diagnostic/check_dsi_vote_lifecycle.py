#!/usr/bin/env python3
"""Exercise actual integrated MSM DSI power / DCS callbacks with mocked resources."""
from pathlib import Path
import subprocess
import sys
import tempfile

if len(sys.argv) != 2:
    raise SystemExit(f"Usage: {sys.argv[0]} /path/to/integrated/ACK")
base = Path(sys.argv[1]) / "drivers/gpu/drm/msm/dsi"
host = (base / "dsi_host.c").read_text()
manager = (base / "dsi_manager.c").read_text()

def extract(source, name):
    start = source.rindex("\n", 0, source.index(name + "(")) + 1
    end = source.index("{", start)
    depth = 1
    while depth:
        end += 1
        depth += (source[end] == "{") - (source[end] == "}")
    return source[start:end+1]

prefix = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <stddef.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
struct fixture;
struct device { struct fixture *f; };
struct platform_device { struct device dev; };
struct regulator_bulk_data { struct fixture *f; };
struct clk { struct fixture *f; int index; int refs; };
struct mutex { pthread_mutex_t lock; };
struct msm_dsi_host;
struct msm_dsi_config { int num_regulators; };
struct msm_dsi_host_cfg_ops {
    int (*link_clk_set_rate)(struct msm_dsi_host *);
    int (*link_clk_enable)(struct msm_dsi_host *);
    void (*link_clk_disable)(struct msm_dsi_host *);
    void (*link_clk_unset_rate)(struct msm_dsi_host *);
};
struct msm_dsi_cfg_handler {
    struct msm_dsi_config *cfg;
    struct msm_dsi_host_cfg_ops *ops;
};
struct mipi_dsi_host { int unused; };
struct mipi_dsi_msg {
    const void *tx_buf;
    size_t tx_len;
    void *rx_buf;
    size_t rx_len;
    unsigned flags;
};
struct msm_dsi_phy_shared_timings { bool byte_intf_clk_div_2; };
struct msm_dsi_phy { int unused; };
struct msm_dsi_host {
    struct mipi_dsi_host base;
    struct platform_device *pdev;
    const struct msm_dsi_cfg_handler *cfg_hnd;
    struct clk *esc_clk, *byte_clk, *pixel_clk, *byte_intf_clk;
    struct regulator_bulk_data *supplies;
    struct mutex dev_mutex;
    bool power_on;
    unsigned long byte_clk_rate, pixel_clk_rate, byte_intf_clk_rate;
    int id;
    u32 dma_cmd_ctrl_restore;
};
struct fixture {
    struct msm_dsi_host h;
    struct platform_device p;
    struct regulator_bulk_data supplies;
    struct clk clocks[4];
    int fail, pm, rails, set, unset, commands, mmio;
    unsigned long vote, original_vote;
    bool sfpb, ctrl;
};
enum { FAIL_REG=1, FAIL_PM, FAIL_OPP, FAIL_PCLK, FAIL_INTF,
       FAIL_ESC, FAIL_BYTE, FAIL_PIXEL, FAIL_BYTE_INTF, FAIL_PINCTRL };
#define DBG(...) ((void)0)
#define pr_err(...) ((void)0)
#define dev_err(dev, ...) ((void)(dev))
#define REG_DSI_CTRL 0
#define DSI_CTRL_CMD_MODE_EN 2
#define DSI_CTRL_ENABLE 4
#define DSI_IRQ_MASK_CMD_DMA_DONE 8
#define MIPI_DSI_MSG_USE_LPM 1
static atomic_bool blocked;
static void mutex_lock(struct mutex *m) {
    int ret = pthread_mutex_trylock(&m->lock);
    if (ret == EBUSY) {
        atomic_store(&blocked, true);
        ret = pthread_mutex_lock(&m->lock);
    }
    assert(ret == 0);
}
static void mutex_lock_nested(struct mutex *m, int id) { assert(id==0 || id==1); mutex_lock(m); }
static void mutex_unlock(struct mutex *m) { assert(pthread_mutex_unlock(&m->lock)==0); }
static struct msm_dsi_host *to_msm_dsi_host(struct mipi_dsi_host *host) {
    return (struct msm_dsi_host *)((char*)host - offsetof(struct msm_dsi_host, base));
}
static struct fixture *fx(struct msm_dsi_host *h) { return h->pdev->dev.f; }
static void all_clocks(struct fixture *f, int n) { for(int i=0;i<4;i++)assert(f->clocks[i].refs==n); }
static int regulator_bulk_enable(int n, struct regulator_bulk_data *s) {
    struct fixture *f=s->f; assert(n==2 && !f->rails); if(f->fail==FAIL_REG)return -EIO;f->rails++;return 0;
}
static void regulator_bulk_disable(int n, struct regulator_bulk_data *s) {
    struct fixture *f=s->f;assert(n==2 && f->rails==1 && !f->pm && !f->vote);f->rails--;
}
static int pm_runtime_resume_and_get(struct device *d) {
    struct fixture *f=d->f;assert(f->rails);if(f->fail==FAIL_PM)return -EIO;f->pm++;return 0;
}
static void pm_runtime_put(struct device *d) { assert(d->f->pm>0);d->f->pm--; }
static int dev_pm_opp_set_rate(struct device *d, unsigned long rate) {
    struct fixture *f=d->f;assert(f->pm>0);
    if(rate){
        f->set++;assert(rate==f->h.byte_clk_rate);
        if(f->fail==FAIL_OPP)return -EIO;
        f->vote=f->original_vote=rate;
    }else{all_clocks(f,0);f->vote=0;f->unset++;}
    return 0;
}
static int clk_set_rate(struct clk *c, unsigned long rate) {
    struct fixture *f=c->f;assert(f->vote && f->pm>0 && rate>0);
    return ((c->index==2 && f->fail==FAIL_PCLK) || (c->index==3 && f->fail==FAIL_INTF)) ? -EIO : 0;
}
static int clk_prepare_enable(struct clk *c) {
    struct fixture *f=c->f;assert(f->vote && f->pm>0);
    if(f->fail==FAIL_ESC+c->index)return -EIO;
    c->refs++;return 0;
}
static void clk_disable_unprepare(struct clk *c) {assert(c->refs>0);c->refs--;}
static void msm_dsi_sfpb_config(struct msm_dsi_host *h, bool en) {fx(h)->sfpb=en;}
static int pinctrl_pm_select_default_state(struct device *d) {return d->f->fail==FAIL_PINCTRL ? -EIO : 0;}
static void pinctrl_pm_select_sleep_state(struct device *d) {(void)d;}
static void dsi_timing_setup(struct msm_dsi_host *h, bool b) {(void)b;all_clocks(fx(h),1);assert(fx(h)->vote);}
static void dsi_sw_reset(struct msm_dsi_host *h) {(void)h;}
static void dsi_ctrl_enable(struct msm_dsi_host *h, struct msm_dsi_phy_shared_timings *t, struct msm_dsi_phy *p) {(void)t;(void)p;fx(h)->ctrl=true;}
static void dsi_ctrl_disable(struct msm_dsi_host *h) {fx(h)->ctrl=false;}
static void mmio(struct msm_dsi_host *h) {struct fixture *f=fx(h);assert(f->ctrl && f->vote && f->pm==2);all_clocks(f,2);f->mmio++;}
static u32 dsi_read(struct msm_dsi_host *h, int r) {(void)r;mmio(h);return 0;}
static void dsi_write(struct msm_dsi_host *h, int r, u32 v) {(void)r;(void)v;mmio(h);}
static void dsi_intr_ctrl(struct msm_dsi_host *h, int r, int v) {(void)r;(void)v;mmio(h);}
static void dsi_set_tx_power_mode(int value, struct msm_dsi_host *h) {(void)value;mmio(h);}
static int msm_dsi_host_cmd_rx(struct mipi_dsi_host *h, const struct mipi_dsi_msg *m) {struct fixture *f=fx(to_msm_dsi_host(h));assert(f->vote);f->commands++;return m->rx_len;}
static int msm_dsi_host_cmd_tx(struct mipi_dsi_host *h, const struct mipi_dsi_msg *m) {struct fixture *f=fx(to_msm_dsi_host(h));assert(f->vote);f->commands++;return m->tx_len;}
struct msm_dsi { struct mipi_dsi_host *host; };
static struct msm_dsi hosts[2];
static bool bonded;
#define DSI_0 0
#define IS_SYNC_NEEDED() (bonded)
static struct msm_dsi *dsi_mgr_get_dsi(int id){return &hosts[id];}
'''
parts = [extract(host, n) for n in (
    'dsi_link_clk_set_rate_6g', 'dsi_link_clk_enable_6g',
    'dsi_link_clk_unset_rate_6g', 'dsi_link_clk_disable_6g',
    'msm_dsi_host_xfer_prepare', 'msm_dsi_host_xfer_restore',
    'msm_dsi_host_power_on', 'msm_dsi_host_power_off')]
parts += [extract(manager, 'msm_dsi_manager_cmd_xfer')]
suffix = r'''
static struct msm_dsi_config config={.num_regulators=2};
static struct msm_dsi_host_cfg_ops ops={dsi_link_clk_set_rate_6g,dsi_link_clk_enable_6g,dsi_link_clk_disable_6g,dsi_link_clk_unset_rate_6g};
static struct msm_dsi_cfg_handler cfg={&config,&ops};
static void init(struct fixture *f,int id) {
    memset(f,0,sizeof(*f));f->p.dev.f=f;f->supplies.f=f;f->h.pdev=&f->p;f->h.cfg_hnd=&cfg;f->h.supplies=&f->supplies;
    f->h.id=id;f->h.byte_clk_rate=123000000;f->h.pixel_clk_rate=234000000;assert(pthread_mutex_init(&f->h.dev_mutex.lock,NULL)==0);
    for(int i=0;i<4;i++){f->clocks[i].f=f;f->clocks[i].index=i;}
    f->h.esc_clk=&f->clocks[0];f->h.byte_clk=&f->clocks[1];f->h.pixel_clk=&f->clocks[2];f->h.byte_intf_clk=&f->clocks[3];hosts[id].host=&f->h.base;
}
static int on(struct fixture *f){struct msm_dsi_phy_shared_timings t={0};struct msm_dsi_phy p={0};return msm_dsi_host_power_on(&f->h.base,&t,bonded,&p);}
static void off(struct fixture *f){assert(msm_dsi_host_power_off(&f->h.base)==0);}
static void clean(struct fixture *f){all_clocks(f,0);assert(!f->h.power_on && !f->vote && !f->sfpb && !f->ctrl && !f->pm && !f->rails);}
static void active(struct fixture *f){all_clocks(f,1);assert(f->h.power_on && f->vote==f->original_vote && f->sfpb && f->ctrl && f->pm==1 && f->rails==1);}
static void *off_thread(void *arg){off(arg);return NULL;}
int main(void){
    struct fixture f,g;init(&f,0);init(&g,1);
    unsigned char payload=0x51;struct mipi_dsi_msg msg={.tx_buf=&payload,.tx_len=1,.flags=MIPI_DSI_MSG_USE_LPM};
    assert(msm_dsi_host_xfer_prepare(&f.h.base,&msg)==-EINVAL);clean(&f);
    for(int stage=FAIL_REG;stage<=FAIL_PINCTRL;stage++){
        f.fail=stage;assert(on(&f)==-EIO);clean(&f);
        f.fail=0;assert(on(&f)==0);active(&f);off(&f);clean(&f);
    }
    f.set=f.unset=0;assert(on(&f)==0);assert(on(&f)==0);active(&f);
    for(int i=0;i<128;i++){assert(msm_dsi_manager_cmd_xfer(0,&msg)==1);active(&f);assert(f.set==1 && f.unset==0);}
    int cmd=f.commands, io=f.mmio;
    for(int stage=FAIL_PM;stage<=FAIL_BYTE_INTF;stage++){
        if(stage==FAIL_OPP || stage==FAIL_PCLK || stage==FAIL_INTF)continue;
        f.fail=stage;assert(msm_dsi_manager_cmd_xfer(0,&msg)==-EIO);active(&f);assert(f.commands==cmd && f.mmio==io && f.set==1 && f.unset==0);
    }
    f.fail=0;assert(msm_dsi_manager_cmd_xfer(0,&msg)==1);active(&f);off(&f);off(&f);clean(&f);assert(f.unset==1);
    /* Full modeset / off-on: retain the new mode's already selected rate. */
    for(int i=0;i<8;i++){f.h.byte_clk_rate+=1000;assert(on(&f)==0);assert(msm_dsi_manager_cmd_xfer(0,&msg)==1);active(&f);off(&f);clean(&f);}
    /* A pending host power-off waits until actual transfer restore. */
    assert(on(&f)==0);assert(msm_dsi_host_xfer_prepare(&f.h.base,&msg)==0);pthread_t th;atomic_store(&blocked,false);assert(pthread_create(&th,NULL,off_thread,&f)==0);
    while (!atomic_load(&blocked)) { sched_yield(); }
    assert(f.vote && f.pm==2 && f.ctrl);all_clocks(&f,2);
    msm_dsi_host_xfer_restore(&f.h.base,&msg);assert(pthread_join(th,NULL)==0);clean(&f);
    /* Actual bonded manager path: host1 failure unwinds successful host0. */
    bonded=true;assert(on(&f)==0 && on(&g)==0);active(&f);active(&g);
    int fset=f.set, funset=f.unset,gset=g.set,gunset=g.unset;
    g.fail=FAIL_PIXEL;assert(msm_dsi_manager_cmd_xfer(1,&msg)==-EIO);active(&f);active(&g);
    g.fail=0;assert(msm_dsi_manager_cmd_xfer(1,&msg)==1);active(&f);active(&g);
    assert(f.set==fset && f.unset==funset && g.set==gset && g.unset==gunset);off(&f);off(&g);clean(&f);clean(&g);
    puts("PASS: active DCS retains selected OPP, balanced clocks/PM/regulators, failed enable recovery, complete power cycles, in-flight transfer vs power-off, bonded unwind");
    pthread_mutex_destroy(&f.h.dev_mutex.lock);pthread_mutex_destroy(&g.h.dev_mutex.lock);return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='flame-dsi-test-') as td:
    src=Path(td)/'test.c'; exe=Path(td)/'test'
    src.write_text(prefix+'\n'.join(parts)+suffix)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-pthread',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
