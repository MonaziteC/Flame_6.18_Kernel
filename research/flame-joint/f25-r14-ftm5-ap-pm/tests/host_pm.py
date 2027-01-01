#!/usr/bin/env python3
"""Compile the actual patched callback bodies with injectable I/O + IRQ facades; no attached device or hardware claims."""
import pathlib,sys,tempfile,subprocess
p=pathlib.Path(sys.argv[1])
src=p.read_text()
a=src.index('static bool flame_uses_ap_pm')
b=src.index('static SIMPLE_DEV_PM_OPS',a)
u=src.index('int fts_set_bus_ref(struct fts_ts_info *info, u16 ref, bool enable)\n{');v=src.index('\n}',u)+2
assert '\n\tif (info->flame_pm_blocked)' in src[u:v]
header=r"""
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <assert.h>
#define IS_ENABLED(x) 0
#define FTS_BUS_REF_SCREEN_ON 1
#define FTS_BUS_REF_IRQ 2
#define ERROR_OP_NOT_ALLOW -112
#define ERROR_TIMEOUT -110
#define pr_debug(...) (void)0
#define pr_err(...) (void)0
#define HZ 100
typedef unsigned short u16;
#define SCAN_MODE_ACTIVE 0
#define OK 0
#define READ_ONCE(x) (x)
#define dev_info(...) (void)0
#define dev_err(...) (void)0
#define dev_warn_ratelimited(...) (void)0
struct cl { int irq; };
struct device { void *of_node; };
struct fts_ts_info {
    struct device *dev; struct cl *client;
    bool flame_pm_fault, flame_pm_blocked, flame_sense_ready, irq_enabled, sensor_sleep, gesture_enabled;
    int bus_mutex, resume_bit, bus_resumed;
    unsigned int bus_refmask, mode;
    struct { bool is_running; } touchsim; unsigned char flame_resume_scan;
};
static struct cl cl={42}; static struct device d;
static struct fts_ts_info g;
static char seq[60]; static int q,fail,depth; static bool guarded=true;
static void mark(char c){assert(q<59);seq[q++]=c;seq[q]=0;}
static bool of_machine_is_compatible(const char *s){return guarded && !strcmp(s,"google,floral-sm8150");}
static bool of_device_is_compatible(void *n,const char *s){return !strcmp(s,"st,fts");}
static bool of_property_present(void *n,const char *s){return false;}
static struct fts_ts_info *dev_get_drvdata(struct device *x){return &g;}
static void mutex_lock(int *v){assert(!*v);*v=1;}
static void mutex_unlock(int *v){assert(*v);*v=0;}
int fts_set_bus_ref(struct fts_ts_info *,u16,bool);
static void fts_aggregate_bus_state(struct fts_ts_info *g){assert(g->bus_mutex && !g->flame_pm_blocked);}
static void wait_for_completion_timeout(int *unused, int hz){}
static void disable_irq(int i){assert(!g.bus_mutex && g.flame_pm_blocked && !depth && i==42);depth=1;assert(fts_set_bus_ref(&g,FTS_BUS_REF_IRQ,true)==-EBUSY);assert(g.bus_refmask==1);mark('D');}
static void enable_irq(int i){assert(!g.flame_pm_blocked && depth && i==42);depth=0;mark('E');}
static int setScanMode(int mode,int setting){assert(!g.bus_mutex && g.flame_pm_blocked && depth && mode==0);assert(setting==0 || setting==0xF5);mark(setting?'A':'S');return (fail&(setting?4:1))?-99:0;}
static int flushFIFO(void){assert(depth && g.flame_pm_blocked);mark('F');return (fail&2)?-88:0;}
static void release_all_touches(struct fts_ts_info *p){assert(depth && g.flame_pm_blocked);mark('T');}
"""
tests=r"""
static void fresh(void){
    g=(struct fts_ts_info){.dev=&d,.client=&cl,.flame_sense_ready=true,.irq_enabled=true,.bus_refmask=1,.resume_bit=1,.mode=0x00F50000}; guarded=true;depth=fail=q=0;seq[0]=0;
}
int main(void){
 fresh();assert(fts_pm_suspend(&d)==0);assert(!strcmp(seq,"DSFT")&&depth);assert(fts_set_bus_ref(&g,FTS_BUS_REF_IRQ,true)==-EBUSY && fts_set_bus_ref(&g,8,true)==-EBUSY);assert(fts_pm_resume(&d)==0);assert(!strcmp(seq,"DSFTAE")&&!depth);
 assert(fts_pm_resume(&d)==0 && !strcmp(seq,"DSFTAE"));assert(g.mode==0x00F50000 && g.bus_refmask==1);
 fresh();assert(!fts_set_bus_ref(&g,FTS_BUS_REF_IRQ,true));assert(fts_pm_suspend(&d)==-EBUSY && !q);assert(!fts_set_bus_ref(&g,FTS_BUS_REF_IRQ,false));assert(!fts_pm_suspend(&d));assert(fts_set_bus_ref(&g,FTS_BUS_REF_IRQ,true)==-EBUSY && g.bus_refmask==1);assert(!fts_pm_resume(&d));assert(!fts_set_bus_ref(&g,FTS_BUS_REF_IRQ,true));assert(!fts_set_bus_ref(&g,FTS_BUS_REF_IRQ,false));
 for(int i=0;i<12;i++){fresh();switch(i){case 0:g.bus_refmask|=2;break;case 1:g.bus_refmask|=4;break;case 2:g.bus_refmask|=8;break;case 3:g.bus_refmask|=16;break;case 4:g.flame_sense_ready=false;break;case 5:g.irq_enabled=false;break;case 6:g.resume_bit=0;break;case 7:g.sensor_sleep=true;break;case 8:g.gesture_enabled=true;break;case 9:g.touchsim.is_running=true;break;case 10:g.mode=0x01010000;break;case 11:g.mode=0;break;}assert(fts_pm_suspend(&d)==-EBUSY);assert(!q&&!depth&&!g.flame_pm_blocked);}
 fresh();fail=1;assert(fts_pm_suspend(&d)==-EIO && !strcmp(seq,"DSAE")&&!depth&&!g.flame_pm_blocked);
 fresh();fail=2;assert(fts_pm_suspend(&d)==-EIO && !strcmp(seq,"DSFAE")&&!depth&&!g.flame_pm_blocked);
 fresh();fail=5;assert(fts_pm_suspend(&d)==-EIO && !strcmp(seq,"DSA")&&depth&&g.flame_pm_fault);assert(fts_pm_resume(&d)==-EIO && !strcmp(seq,"DSA"));
 fresh();assert(!fts_pm_suspend(&d));assert(fts_pm_suspend(&d)==-EBUSY && !strcmp(seq,"DSFT"));fail=4;assert(fts_pm_resume(&d)==-EIO && !strcmp(seq,"DSFTA")&&depth);assert(fts_pm_suspend(&d)==-EIO);
 fresh();guarded=false;assert(fts_pm_suspend(&d)==-EBUSY&&!q);g.sensor_sleep=true;g.resume_bit=g.bus_refmask=0;assert(!fts_pm_suspend(&d)&&!q);assert(!fts_pm_resume(&d)&&!q);
 puts("PASS: callbacks from input source. PM cycle, paired IRQ, 12 real-owner/state vetoes, rollback of STOP/FLUSH faults, double-fault, double suspend/resume, actual ref acquire before/during/after the IRQ drain, independent IRQ depth, legacy path. Not a device test.");return 0;
}
"""
with tempfile.TemporaryDirectory() as t:
 c=pathlib.Path(t)/'pm.c';exe=c.with_suffix('')
 c.write_text(header+src[u:v]+src[a:b]+tests);subprocess.run(['cc','-std=c11','-Wall','-Werror','-Wno-unused-but-set-variable',str(c),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
