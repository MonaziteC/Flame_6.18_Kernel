#!/usr/bin/env python3
"""Fault injection around actual identify_store + native GENI message gate.
Mocks hardware and driver core only, not the one-shot orchestration logic.
"""
from pathlib import Path
import re,subprocess,tempfile
P=Path(__file__).resolve().parent
s=(P/'modified/drivers/i2c/flame-cold-id/cold-id.c').read_text()
def extract(s,name):
 m=re.search(r'(?m)^(?:static )?[^\n;{}]*\b'+re.escape(name)+r'\s*\(',s)
 assert m,name
 a=s.index('{',m.end());d=1;i=a+1
 while d:
  d+=(s[i]=='{')-(s[i]=='}');i+=1
 return s[m.start():i]+'\n'
base=r'''
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <sys/types.h>
#include <string.h>
#include <stdio.h>
#include <assert.h>
#include <errno.h>
struct kobject {int id;};struct kobj_attribute {int id;};struct device {int id;};struct module {int id;};struct i2c_adapter {struct device dev;};struct i2c_client {int id;};
struct prep_snapshot {int pad;};
static struct module mod;static struct i2c_adapter adap;static struct i2c_client cli;
static int uid,cap,locked,lease,spent,adm,pre_rc,bind_rc,active_rc,active_fault,post_rc,post_drift,adapter_absent,template_bad,bind_count,active_count,unregister_count,putmod,putdev,post_count,pre_count;
static int result=-ENODATA;
static bool fault,quarantine;
static const char *stage;
static int result_lock;
#define GLOBAL_ROOT_UID 0
#define CAP_SYS_ADMIN 1
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define PTR_ERR(p) ((intptr_t)(p))
#define ERR_PTR(n) ((void *)(intptr_t)(n))
static int current_euid(void){return uid;}
static int uid_eq(int a,int b){return a==b;}
static int capable(int c){return cap;}
static int sysfs_streq(const char*a,const char*b){return !strcmp(a,b);}
static int mutex_trylock(int *m){if(locked)return 0;locked=1;return 1;}
static void mutex_unlock(int *m){assert(locked);locked=0;}
static int flame_abc_lease_enter(void){if(adm)return adm;assert(!lease);lease=1;return 0;}
static void flame_abc_lease_exit(bool q){assert(lease);lease=0;quarantine=q;}
static int atomic_cmpxchg(int*p,int a,int b){int o=*p;if(o==a)*p=b;return o;}
static struct i2c_adapter *late_adapter(void){return adapter_absent?NULL:&adap;}
static bool late_unowned_template(void){return !template_bad;}
static int perform(struct i2c_adapter*a,struct i2c_client*c,bool passive,struct prep_snapshot*o,const struct prep_snapshot*expected){
 assert(lease && a==&adap);
 if(passive){assert(!c && o && !expected);pre_count++;o->pad=7;stage="cold-preparation-admissible";return pre_rc;}
 assert(c==&cli && !o && expected && expected->pad==7);
 active_count++;fault=active_fault;stage=active_fault?"quarantined":"cold-restored";return active_rc;
}
static struct i2c_client *late_bind(struct i2c_adapter*a,struct module**o){assert(lease && a==&adap);bind_count++;*o=&mod;stage="late-bind-address-owner";return bind_rc?ERR_PTR(bind_rc):&cli;}
static void i2c_unregister_device(struct i2c_client*c){assert(lease && c==&cli && !fault);unregister_count++;}
static int passive_snapshot(struct prep_snapshot*p){assert(lease);post_count++;p->pad=post_drift?8:7;stage="cold-preparation-admissible";return post_rc;}
static bool snapshot_same(const struct prep_snapshot*a,const struct prep_snapshot*b){return a->pad==b->pad;}
static void module_put(struct module*m){assert(m==&mod);putmod++;}
static void put_device(struct device*d){assert(d==&adap.dev);putdev++;}
static void reset(void){uid=0;cap=1;locked=lease=spent=adm=pre_rc=bind_rc=active_fault=post_rc=post_drift=adapter_absent=template_bad=bind_count=active_count=unregister_count=putmod=putdev=pre_count=post_count=fault=quarantine=0;result=-ENODATA;active_rc=0x42;stage="not-attempted";}
'''
tests=r'''
static int identify(void){return identify_store(NULL,NULL,"identify-cold-once",18);}
static void test_owner(void){
 reset(); assert(identify()==18 && result==0x42 && !fault && !quarantine && bind_count==1&&active_count==1&&unregister_count==1&&pre_count==1&&post_count==1&&putmod==1&&putdev==1);
 assert(!strcmp(stage,"cold-restored"));assert(identify()==-EALREADY && bind_count==1 && active_count==1);
 reset();uid=2000;assert(identify()==-EPERM&&!spent&&!bind_count);
 reset();cap=0;assert(identify()==-EPERM&&!spent&&!bind_count);
 reset();adm=-EBUSY;assert(identify()==-EBUSY&&!spent&&!bind_count);
 reset();assert(identify_store(NULL,NULL,"other",5)==-EINVAL&&!spent);
 reset();adapter_absent=1;assert(identify()==-ENODEV&&!bind_count&&!active_count);
 reset();template_bad=1;assert(identify()==-EPROTO&&!bind_count&&!active_count);
 reset();pre_rc=-EPROTO;assert(identify()==-EPROTO&&!bind_count&&!active_count&&!post_count);
 reset();bind_rc=-EBUSY;assert(identify()==-EBUSY && bind_count==1 && !active_count && !unregister_count && post_count==1 && !fault && putmod==1);
 reset();bind_rc=-EIO;post_drift=1;assert(identify()==-EPROTO && fault && quarantine && !active_count && post_count==1 && !putmod);
 reset();active_rc=-EPROTO;assert(identify()==-EPROTO && unregister_count==1 && post_count==1 && !fault);
 reset();active_rc=-EIO;active_fault=1;assert(identify()==-EIO && fault&&quarantine&& !unregister_count&&!post_count&&putmod==1);
 reset();post_drift=1;assert(identify()==-EPROTO && result<0&&fault&&quarantine&&unregister_count==1&&post_count==1&&!putmod);
 reset();post_rc=-EIO;assert(identify()==-EIO && result<0&&fault&&quarantine&&unregister_count==1&&!putmod);
 puts("PASS actual late one-shot gate: privilege, lease, exact template, all failures, immutable expected prebind, teardown proof, quarantine/retention");
}
'''
# Actual message filter source used by compiled native GENI. The adapter
# marked but incapable must deny even valid-looking 0x66 message shape.
shape=(P/'src/geni-shape.inc').read_text()
shape_mock=r'''
#define I2C_M_RD 1
struct i2c_msg{uint16_t addr,flags,len;uint8_t *buf;};
struct geni_i2c_dev{bool abc_late_marked,abc_late_id;};
static bool token;
static bool flame_abc_id_xfer_allowed(struct i2c_adapter*a,struct i2c_msg*m,int n){return token;}
static int shape_gate(struct geni_i2c_dev*gi2c,struct i2c_adapter*adap,struct i2c_msg*msgs,int num){
 bool abc_id=false;int i;
'''
shape_test=r'''
 return 0;
}
static void test_shape(void){
 uint8_t reg=0,value=0;
 struct i2c_msg m[2]={{0x66,0,1,&reg},{0x66,I2C_M_RD,1,&value}};
 struct geni_i2c_dev g={0};
 token=false;assert(!shape_gate(&g,&adap,m,2)); /* other controllers unchanged */
 g.abc_late_marked=true;assert(shape_gate(&g,&adap,m,2)==-EPERM);
 token=true;assert(shape_gate(&g,&adap,m,2)==-EPERM); /* marked but no FIFO capability */
 g.abc_late_id=true;token=false;assert(shape_gate(&g,&adap,m,2)==-EPERM);
 token=true;assert(!shape_gate(&g,&adap,m,2));assert(shape_gate(&g,&adap,m,1)==-EPROTO);
 reg=1;assert(shape_gate(&g,&adap,m,2)==-EPROTO);reg=0;
 m[0].len=32;assert(shape_gate(&g,&adap,m,2)==-EPROTO);m[0].len=1;
 m[1].flags=0x0201;assert(shape_gate(&g,&adap,m,2)==-EPROTO);m[1].flags=I2C_M_RD;
 m[1].addr=0x24;assert(shape_gate(&g,&adap,m,2)==-EPROTO);m[0].addr=0x24;
 assert(!shape_gate(&g,&adap,m,2)); /* other bus addresses unchanged */
 puts("PASS native GENI exact marked-adapter deny, no capability/token, invalid shape/length/register/flags/address; other devices unchanged");
}
'''
with tempfile.TemporaryDirectory(prefix='abc-late-') as d:
 c=Path(d)/'test.c';exe=Path(d)/'test'
 c.write_text(base+extract(s,'identify_store')+tests+shape_mock+shape+shape_test+'int main(void){test_owner();test_shape();return 0;}\n')
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-sign-compare',str(c),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
