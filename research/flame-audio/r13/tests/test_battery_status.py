from pathlib import Path
import sys,tempfile,subprocess,re
source=Path(sys.argv[1] if len(sys.argv)>1 else "common/drivers/power/supply/max1720x_battery.c").read_text()
legacy='#include <assert.h>\n#include <stdint.h>\n#include <errno.h>\n#include <stdio.h>\n#include <string.h>\n#define BIT(n) (1U << (n))\ntypedef int16_t s16;\nenum { POWER_SUPPLY_STATUS_UNKNOWN, POWER_SUPPLY_STATUS_CHARGING, POWER_SUPPLY_STATUS_DISCHARGING, POWER_SUPPLY_STATUS_NOT_CHARGING, POWER_SUPPLY_STATUS_FULL };\nunion power_supply_propval { int intval; };\nstruct fake_regmap { unsigned int regs[256]; int fail_at; unsigned int reads; };\nstruct max1720x_device_info { struct fake_regmap *regmap; };\nstatic int regmap_read(struct fake_regmap *m, unsigned int reg, unsigned int *out)\n{\n    ++m->reads;\n    if ((int)m->reads == m->fail_at) return -EIO;\n    assert(reg < 256);\n    *out=m->regs[reg];\n    return 0;\n}\n\n#define MAX172XX_STATUS\nstatic int cases;\nstatic void check(s16 now, s16 avg, s16 term, unsigned int soc, unsigned int full, unsigned int st, int want_ret, int want_status, int expected_reads)\n{\n    struct fake_regmap m={0};\n    struct max1720x_device_info info={&m};\n    union power_supply_propval val={.intval=9999};\n    m.regs[MAX172XX_STATUS]=st;\n    m.regs[MAX172XX_CURRENT]=(uint16_t)now;\n    m.regs[MAX172XX_AVG_CURRENT]=(uint16_t)avg;\n    m.regs[MAX172XX_ICHGTERM]=(uint16_t)term;\n    m.regs[MAX172XX_REPSOC]=soc*256;\n    m.regs[MAX172XX_FULLSOC_THR]=full*256;\n    assert(max1720x_battery_status(&info,&val)==want_ret);\n    assert(val.intval==(want_ret ? 9999 : want_status));\n    assert(m.reads==(unsigned int)expected_reads);\n    cases++;\n}\nint main(void)\n{\n    int C=POWER_SUPPLY_STATUS_CHARGING,D=POWER_SUPPLY_STATUS_DISCHARGING,N=POWER_SUPPLY_STATUS_NOT_CHARGING,F=POWER_SUPPLY_STATUS_FULL,U=POWER_SUPPLY_STATUS_UNKNOWN;\n    check(500,500,100,45,95,0,0,C,6);\n    check(-500,-500,100,45,95,0,0,D,6);\n    check(0,0,100,45,95,0,0,N,6);\n    check(0,0,100,95,95,0,0,F,6);\n    check(99,99,100,94,95,0,0,N,6);\n    check(99,99,100,95,95,0,0,F,6);\n    check(100,100,100,45,95,0,0,D,6);\n    check(101,100,100,45,95,0,0,C,6);\n    check(500,-100,100,45,95,0,0,C,6);\n    check(-500,500,100,45,95,0,0,D,6);\n    check(32767,32767,100,45,95,0,0,C,6);\n    check(-32768,-32768,100,45,95,0,0,D,6);\n    check(500,500,0,45,95,0,-ERANGE,0,6);\n    check(500,500,-1,45,95,0,-ERANGE,0,6);\n    check(500,500,100,45,0,0,-ERANGE,0,6);\n    check(500,500,100,45,101,0,-ERANGE,0,6);\n    check(500,500,100,101,95,0,-ERANGE,0,6);\n    check(32767,32767,0,101,0,MAX172XX_STATUS_BAT_ABSENT,0,U,1);\n    for(int i=1;i<=6;i++) {\n        struct fake_regmap m={.fail_at=i};\n        struct max1720x_device_info info={&m};\n        union power_supply_propval val={.intval=9999};\n        m.regs[MAX172XX_CURRENT]=500;\n        m.regs[MAX172XX_AVG_CURRENT]=500;\n        m.regs[MAX172XX_ICHGTERM]=100;\n        m.regs[MAX172XX_REPSOC]=45*256;\n        m.regs[MAX172XX_FULLSOC_THR]=95*256;\n        assert(max1720x_battery_status(&info,&val)==-EIO);\n        assert(val.intval==9999 && m.reads==(unsigned int)i);\n        cases++;\n    }\n    printf("%d cases PASS; original candidate read-only classifier, absent/invalid/threshold/high signed current and every regmap error.\\n",cases);\n    return 0;\n}\n'
def take(a,b):
 i=source.index(a);return source[i:source.index(b,i)]
# The source under test supplies these exact production helpers and constants.
props=take('static const enum power_supply_property max1720x_battery_props[]','/* Convert regs value')
assert 'POWER_SUPPLY_PROP_STATUS,' in props
getter=take('case POWER_SUPPLY_PROP_STATUS:', 'case POWER_SUPPLY_PROP_HEALTH:')
assert 'max1720x_battery_status(info, val)' in getter
prefix=legacy[:legacy.index('struct max1720x_device_info {')]
prefix+='''
#include <stdbool.h>
#include <stddef.h>
struct power_supply { unsigned notifications; };
struct work_struct { int unused; };
struct delayed_work { struct work_struct work; bool disabled; unsigned scheduled; };
struct max1720x_device_info {
 struct fake_regmap *regmap;
 struct power_supply *bat;
 struct delayed_work status_work;
 int last_status;
};
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define to_delayed_work(p) container_of(p,struct delayed_work,work)
static const void *system_freezable_wq=(void *)1;
static unsigned long msecs_to_jiffies(unsigned long n) {return n;}
static unsigned long round_jiffies_relative(unsigned long n) {return n;}
static bool queue_delayed_work(const void *q,struct delayed_work *w,unsigned long delay) {
 assert(q==system_freezable_wq && delay==5000);
 if (w->disabled) return false;
 w->scheduled++;return true;
}
static bool disable_delayed_work_sync(struct delayed_work *w) {
 w->disabled=true; return true;
}
static void power_supply_changed(struct power_supply *p) {p->notifications++;}
'''
prefix+=legacy[legacy.index('static int regmap_read'):legacy.index('#define MAX172XX_STATUS')]
for key in ['MAX172XX_STATUS','MAX172XX_STATUS_BAT_ABSENT','MAX172XX_CURRENT','MAX172XX_AVG_CURRENT','MAX172XX_ICHGTERM','MAX172XX_REPSOC','MAX172XX_FULLSOC_THR']:
    prefix+=re.search(r'^#define '+key+r'\b.*$',source,re.M)[0]+'\n'
prefix+=take('static int max172xx_percent_to_ps', 'static int max172xx_voltage_to_ps')
prefix+=take('static int max1720x_classify_charge_state', 'static int max1720x_battery_get_property')
prefix+='''
#define POWER_SUPPLY_PROP_STATUS 0
static int entry_get_property(struct max1720x_device_info *info, int prop, union power_supply_propval *val) {
 switch(prop) {
 '''
prefix+=getter
prefix+='default:return -EINVAL; } }\n'
post=legacy[legacy.index('static int cases;'):]
post=post.replace('max1720x_battery_status(&info,&val)', 'entry_get_property(&info,POWER_SUPPLY_PROP_STATUS,&val)')
post=post.replace('struct max1720x_device_info info={&m};','struct max1720x_device_info info={.regmap=&m};')
notify=r'''
static void test_notifications(void)
{
    struct fake_regmap m={0};
    struct power_supply bat={0};
    struct max1720x_device_info info={.regmap=&m,.bat=&bat,.last_status=-1};
    m.regs[MAX172XX_CURRENT]=(uint16_t)-500;
    m.regs[MAX172XX_AVG_CURRENT]=(uint16_t)-500;
    m.regs[MAX172XX_ICHGTERM]=100;
    m.regs[MAX172XX_REPSOC]=45*256;
    m.regs[MAX172XX_FULLSOC_THR]=95*256;
    max1720x_queue_status_work(&info);
    assert(info.status_work.scheduled==1);
    max1720x_status_work(&info.status_work.work);
    assert(bat.notifications==1 && info.last_status==POWER_SUPPLY_STATUS_DISCHARGING);
    cases++;
    max1720x_status_work(&info.status_work.work);
    assert(bat.notifications==1 && info.last_status==POWER_SUPPLY_STATUS_DISCHARGING);
    cases++;
    m.regs[MAX172XX_CURRENT]=500;m.regs[MAX172XX_AVG_CURRENT]=500;
    max1720x_status_work(&info.status_work.work);
    assert(bat.notifications==2 && info.last_status==POWER_SUPPLY_STATUS_CHARGING);
    cases++;
    m.reads=0;m.fail_at=2; // original read error propagates to getter, no fake event
    max1720x_status_work(&info.status_work.work);
    assert(bat.notifications==2 && info.last_status==POWER_SUPPLY_STATUS_CHARGING);
    cases++;
    m.fail_at=0;
    m.regs[MAX172XX_CURRENT]=0;m.regs[MAX172XX_AVG_CURRENT]=0;
    m.regs[MAX172XX_REPSOC]=95*256;
    max1720x_status_work(&info.status_work.work);
    assert(bat.notifications==3 && info.last_status==POWER_SUPPLY_STATUS_FULL);
    cases++;
    m.regs[MAX172XX_STATUS]=MAX172XX_STATUS_BAT_ABSENT;
    max1720x_status_work(&info.status_work.work);
    assert(bat.notifications==4 && info.last_status==POWER_SUPPLY_STATUS_UNKNOWN);
    cases++;
    assert(info.status_work.scheduled==7);
    max1720x_stop_status_work(&info);
    max1720x_queue_status_work(&info);
    assert(info.status_work.disabled && info.status_work.scheduled==7);cases++;
}
'''
post=post.replace('int main(void)',notify+'\nint main(void)')
post=post.replace('    printf("%d cases PASS; original candidate read-only classifier, absent/invalid/threshold/high signed current and every regmap error.\\n",cases);','    test_notifications();\n    printf("%d cases PASS; production property handler and actual status work (mock register/workqueue).\\n",cases);')
assert 'test_notifications();' in post
probe=take('static int max1720x_probe(struct i2c_client *client)','static const struct of_device_id')
assert probe.index('devm_power_supply_register')<probe.index('INIT_DEFERRABLE_WORK')<probe.index('devm_add_action_or_reset')<probe.index('max1720x_queue_status_work')
assert re.search(r'if \(ret\)\s*return ret;\s*max1720x_queue_status_work',probe)
with tempfile.TemporaryDirectory(prefix='max1720x-status-') as t:
 f=Path(t)/'test.c';f.write_text(prefix+post)
 subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',t+'/test'],check=True)
 subprocess.run([t+'/test'],check=True)

